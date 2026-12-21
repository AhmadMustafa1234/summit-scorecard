"""Observation collector for Cascades stations, through the Synoptic Data API.

Synoptic serves NWAC's mountain stations (Camp Muir and others). The account
is a trial that only serves about the last 7 days, so this runs daily to build
a continuous record that would otherwise be lost.

Saves one untouched API response per station per UTC day:
data/raw/synoptic/<station>/<YYYY-MM-DD>.json.gz, wrapped like every other raw
file. Only finished days are saved, and days that already have a file are
skipped, so reruns never duplicate or overwrite.

The token comes from the SYNOPTIC_TOKEN env var. It is added only to the URL
that is sent, never to the URL that is saved, and errors are reported without
URLs, so it can't leak into the repo or the logs.

Run:  uv run python -m pipeline.collect_synoptic
"""

import datetime as dt
import os
import sys
from pathlib import Path
from urllib.parse import urlencode

import httpx

from pipeline.shared import fetch_json, save_raw

RAW_DIR = Path("data/raw/synoptic")

API_URL = "https://api.synopticdata.com/v2/stations/timeseries"

# NWAC stations, highest first (elevations in DATA_SOURCES.md).
# PVW54 is Paradise's wind station; PVC54 reports no wind.
STATIONS = ["MU101", "SUN69", "PVW54", "MTB50"]

VARIABLES = ["air_temp", "wind_speed", "wind_gust"]

# The trial refused anything older than about 7 days, so ask for 6.
DAYS_BACK = 6

# Synoptic reports most outcomes in SUMMARY.RESPONSE_CODE, often with HTTP 200.
RESPONSE_OK = 1
RESPONSE_NO_DATA = 2


def synoptic_url(station: str, day: dt.date) -> str:
    """URL for one station's observations over one UTC day (end is inclusive). No token."""
    params = {
        "stid": station,
        "start": f"{day:%Y%m%d}0000",
        "end": f"{day:%Y%m%d}2359",
        "vars": ",".join(VARIABLES),
        "units": "metric",
        "obtimezone": "UTC",
    }
    return f"{API_URL}?{urlencode(params)}"


def raw_path(station: str, day: dt.date) -> Path:
    return RAW_DIR / station / f"{day.isoformat()}.json.gz"


def describe(error: Exception) -> str:
    """A short error description that can't leak the token (httpx messages include the full URL)."""
    if isinstance(error, httpx.HTTPStatusError):
        return f"HTTP {error.response.status_code}"
    return type(error).__name__


def collect(client: httpx.Client, token: str, today: dt.date, **retry) -> list[str]:
    """Save each missing finished day for each station. Returns failures."""
    days = [today - dt.timedelta(days=back) for back in range(DAYS_BACK, 0, -1)]
    failures = []
    for station in STATIONS:
        for day in days:
            path = raw_path(station, day)
            if path.exists():
                continue
            url = synoptic_url(station, day)
            try:
                data = fetch_json(client, f"{url}&{urlencode({'token': token})}", **retry)
            except Exception as error:
                failures.append(f"synoptic/{station}/{day}: {describe(error)}")
                continue
            summary = data.get("SUMMARY", {})
            code = summary.get("RESPONSE_CODE")
            if code == RESPONSE_NO_DATA:
                print(f"empty  {station} {day}: no observations, not saved")
            elif code == RESPONSE_OK:
                save_raw(path, url, data, dt.datetime.now(dt.UTC))
                print(f"saved  {station} {day}")
            else:
                failures.append(f"synoptic/{station}/{day}: code {code}: {summary.get('RESPONSE_MESSAGE')}")
    for failure in failures:
        print(f"FAILED {failure}", file=sys.stderr)
    return failures


def main() -> int:
    token = os.environ.get("SYNOPTIC_TOKEN")
    if not token:
        print("Set SYNOPTIC_TOKEN (see docs/DATA_SOURCES.md).", file=sys.stderr)
        return 1
    today = dt.datetime.now(dt.UTC).date()
    with httpx.Client(timeout=60) as client:
        failures = collect(client, token, today)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
