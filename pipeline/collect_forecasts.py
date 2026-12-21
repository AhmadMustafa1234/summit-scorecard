"""Daily forecast collector.

Saves today's raw forecast for each location from NWS and Open-Meteo as
gzipped JSON at data/raw/<source>/<location>/<YYYY-MM-DD>.json.gz.
Each file wraps the untouched API response with the URL and the UTC time
we fetched it, because Open-Meteo does not report when its model ran.

Rerunning on the same UTC day skips files that already exist, so a day
never gets two pulls. One failing source does not stop the others; the
script exits with code 1 so the scheduled run is marked failed.

Run:  NWS_CONTACT=you@example.com uv run python -m pipeline.collect_forecasts
"""

import datetime as dt
import os
import sys
from pathlib import Path

import httpx

from pipeline.shared import LOCATIONS, fetch_json, save_raw

RAW_DIR = Path("data/raw")

OPEN_METEO_MODELS = ["gfs_seamless", "ecmwf_ifs025", "gem_seamless"]
PRESSURE_LEVELS_HPA = [850, 800, 700, 600]
SURFACE_VARIABLES = ["temperature_2m", "wind_speed_10m", "wind_gusts_10m", "precipitation"]
PRESSURE_VARIABLES = [
    f"{variable}_{level}hPa"
    for variable in ["temperature", "wind_speed", "geopotential_height"]
    for level in PRESSURE_LEVELS_HPA
]


def collection_day(now: dt.datetime) -> dt.date:
    """The UTC date a run belongs to. `now` must carry a time zone."""
    if now.tzinfo is None:
        raise ValueError("now must be time zone aware")
    return now.astimezone(dt.UTC).date()


def raw_path(source: str, location: str, day: dt.date) -> Path:
    return RAW_DIR / source / location / f"{day.isoformat()}.json.gz"


def open_meteo_url(lat: float, lon: float) -> str:
    hourly = ",".join(SURFACE_VARIABLES + PRESSURE_VARIABLES)
    models = ",".join(OPEN_METEO_MODELS)
    return (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat}&longitude={lon}&hourly={hourly}&models={models}"
        "&forecast_days=8&timezone=UTC"
    )


def fetch_nws(client: httpx.Client, lat: float, lon: float, **retry) -> tuple[str, dict]:
    """NWS needs two calls: /points maps lat/lon to a grid cell, then we
    fetch that cell's raw gridpoint forecast."""
    points = fetch_json(client, f"https://api.weather.gov/points/{lat},{lon}", **retry)
    url = points["properties"]["forecastGridData"]
    data = fetch_json(client, url, **retry)
    if "temperature" not in data.get("properties", {}):
        raise ValueError(f"NWS gridpoint response has no temperature series: {url}")
    return url, data


def fetch_open_meteo(client: httpx.Client, lat: float, lon: float, **retry) -> tuple[str, dict]:
    url = open_meteo_url(lat, lon)
    data = fetch_json(client, url, **retry)
    if "hourly" not in data:
        raise ValueError(f"Open-Meteo response has no hourly data: {url}")
    return url, data


SOURCES = {"nws": fetch_nws, "open_meteo": fetch_open_meteo}


def collect(client: httpx.Client, now: dt.datetime, **retry) -> list[str]:
    """Fetch and save every source for every location. Returns failures."""
    day = collection_day(now)
    failures = []
    for location, coords in LOCATIONS.items():
        for source, fetch in SOURCES.items():
            path = raw_path(source, location, day)
            if path.exists():
                print(f"skip   {path} (already collected)")
                continue
            try:
                url, data = fetch(client, coords["lat"], coords["lon"], **retry)
                save_raw(path, url, data, dt.datetime.now(dt.UTC))
                print(f"saved  {path}")
            except Exception as error:
                failures.append(f"{source}/{location}: {error}")
                print(f"FAILED {source}/{location}: {error}", file=sys.stderr)
    return failures


def main() -> int:
    contact = os.environ.get("NWS_CONTACT")
    if not contact:
        print("Set NWS_CONTACT to a contact email (NWS requires one).", file=sys.stderr)
        return 2
    headers = {"User-Agent": f"summit-scorecard ({contact})"}
    with httpx.Client(headers=headers, timeout=60, follow_redirects=True) as client:
        failures = collect(client, dt.datetime.now(dt.UTC))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
