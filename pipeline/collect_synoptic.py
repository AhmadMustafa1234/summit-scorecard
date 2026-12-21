"""Observation collector for Cascades stations, through the Synoptic Data API.

Synoptic serves NWAC's mountain stations (Camp Muir and others). The account
has Open Access for Washington (approved 2026-12-21): one year of history,
counted back from each request. Days older than that are gone for good, so
the year is backfilled once and then collected daily.

Saves one untouched API response per station per UTC day:
data/raw/synoptic/<station>/<YYYY-MM-DD>.json.gz, wrapped like every other raw
file. Only finished days are saved, and days that already have a file are
skipped, so reruns never duplicate or overwrite.

The token comes from the SYNOPTIC_TOKEN env var. It is added only to the URL
that is sent, never to the URL that is saved, and errors are reported without
URLs, so it can't leak into the repo or the logs.

Run:  uv run python -m pipeline.collect_synoptic              # the last DAYS_BACK days
      uv run python -m pipeline.collect_synoptic 2025-12-22   # backfill from a date
"""

import datetime as dt
import os
import sys
import time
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

# Default window for daily runs: a missed day is still re-asked for a week.
DAYS_BACK = 6

# Open Access allows one request at a time; a short pause keeps the backfill polite.
PAUSE_SECONDS = 0.5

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


def collect(
    client: httpx.Client, token: str, today: dt.date, start: dt.date | None = None, pause: float = 0, **retry
) -> list[str]:
    """Save each missing finished day for each station, from start (default:
    DAYS_BACK days ago) to yesterday. Returns failures."""
    start = start or today - dt.timedelta(days=DAYS_BACK)
    days = [start + dt.timedelta(days=offset) for offset in range((today - start).days)]
    failures = []
    for station in STATIONS:
        for day in days:
            path = raw_path(station, day)
            if path.exists():
                continue
            url = synoptic_url(station, day)
            time.sleep(pause)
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


def main(argv: list[str]) -> int:
    token = os.environ.get("SYNOPTIC_TOKEN")
    if not token:
        print("Set SYNOPTIC_TOKEN (see docs/DATA_SOURCES.md).", file=sys.stderr)
        return 1
    today = dt.datetime.now(dt.UTC).date()
    start = dt.date.fromisoformat(argv[0]) if argv else None
    with httpx.Client(timeout=60) as client:
        failures = collect(client, token, today, start, pause=PAUSE_SECONDS)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
