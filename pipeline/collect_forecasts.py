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

import csv
import datetime as dt
import gzip
import json
import os
import sys
import time
from pathlib import Path

import httpx

RAW_DIR = Path("data/raw")
LOCATIONS_CSV = Path("data/reference/locations.csv")


def load_locations(path: Path = LOCATIONS_CSV) -> dict[str, dict]:
    """Locations keyed by name, from the one reference file both Python and SQL use."""
    with path.open() as file:
        return {
            row["location"]: {"lat": float(row["lat"]), "lon": float(row["lon"]), "obs_station": row["obs_station"]}
            for row in csv.DictReader(file)
        }


LOCATIONS = load_locations()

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
    return now.astimezone(dt.timezone.utc).date()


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


def get_with_retries(client: httpx.Client, url: str, attempts: int = 4, first_wait: float = 2.0) -> httpx.Response:
    """GET a URL. Retries network errors, 429 and 5xx with waits of
    first_wait, 2x, 4x... Any other error status fails at once."""
    for attempt in range(attempts):
        last_try = attempt == attempts - 1
        try:
            response = client.get(url)
        except httpx.TransportError:
            if last_try:
                raise
        else:
            retryable = response.status_code == 429 or response.status_code >= 500
            if not retryable or last_try:
                response.raise_for_status()
                return response
        time.sleep(first_wait * 2**attempt)
    raise AssertionError("unreachable")


def fetch_json(client: httpx.Client, url: str, **retry) -> dict:
    return get_with_retries(client, url, **retry).json()


def fetch_text(client: httpx.Client, url: str, **retry) -> str:
    return get_with_retries(client, url, **retry).text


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


def save_raw(path: Path, url: str, data: dict, fetched_at: dt.datetime) -> None:
    """Write via a temp file and rename, so a crash never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {"fetched_at_utc": fetched_at.isoformat(), "url": url, "response": data}
    temp = path.with_name(path.name + ".tmp")
    temp.write_bytes(gzip.compress(json.dumps(record).encode()))
    temp.rename(path)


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
                save_raw(path, url, data, dt.datetime.now(dt.timezone.utc))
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
        failures = collect(client, dt.datetime.now(dt.timezone.utc))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
