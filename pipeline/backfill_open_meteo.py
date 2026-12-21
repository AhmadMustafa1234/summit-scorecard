"""Backfill of past Open-Meteo forecasts at fixed lead times (Previous Runs API).

For each finished calendar month, saves one gzipped JSON per location and
model at data/raw/open_meteo_previous_runs/<location>/<model>/<YYYY-MM>.json.gz,
in the same wrapper as the daily collector (fetched_at_utc, url, response).

`<variable>_previous_dayN` is the value the model forecast N days (N x 24 h)
before the valid time. Pressure levels are not offered with lead offsets
(see docs/DATA_SOURCES.md), so this covers surface variables only.

Months already saved are skipped, so reruns are safe. The current month is
never saved because it is unfinished.

Run:  uv run python -m pipeline.backfill_open_meteo 2024-01
"""

import datetime as dt
import sys
import time
from pathlib import Path

import httpx

from pipeline.collect_forecasts import LOCATIONS, OPEN_METEO_MODELS, SURFACE_VARIABLES, fetch_json, save_raw

RAW_DIR = Path("data/raw/open_meteo_previous_runs")

# Only locations with observations to verify against. Open-Meteo keeps this
# archive, so others can be backfilled later without losing anything.
BACKFILL_LOCATIONS = ["mount_washington"]
LEAD_DAYS = range(1, 8)
PAUSE_SECONDS = 2  # be polite to the free API between requests


def month_start(text: str) -> dt.date:
    return dt.date.fromisoformat(text + "-01")


def finished_months(first: dt.date, today: dt.date) -> list[dt.date]:
    """First day of every month from `first` up to, not including, today's month."""
    months = []
    month = first.replace(day=1)
    while (month.year, month.month) < (today.year, today.month):
        months.append(month)
        month = (month + dt.timedelta(days=32)).replace(day=1)
    return months


def month_end(month: dt.date) -> dt.date:
    return (month + dt.timedelta(days=32)).replace(day=1) - dt.timedelta(days=1)


def previous_runs_url(lat: float, lon: float, model: str, month: dt.date) -> str:
    hourly = ",".join(f"{variable}_previous_day{lead}" for variable in SURFACE_VARIABLES for lead in LEAD_DAYS)
    return (
        "https://previous-runs-api.open-meteo.com/v1/forecast"
        f"?latitude={lat}&longitude={lon}&hourly={hourly}&models={model}"
        f"&start_date={month.isoformat()}&end_date={month_end(month).isoformat()}&timezone=UTC"
    )


def raw_path(location: str, model: str, month: dt.date) -> Path:
    return RAW_DIR / location / model / f"{month:%Y-%m}.json.gz"


def backfill(client: httpx.Client, first: dt.date, today: dt.date, pause: float = PAUSE_SECONDS, **retry) -> list[str]:
    failures = []
    for location in BACKFILL_LOCATIONS:
        coords = LOCATIONS[location]
        for model in OPEN_METEO_MODELS:
            for month in finished_months(first, today):
                path = raw_path(location, model, month)
                if path.exists():
                    continue
                url = previous_runs_url(coords["lat"], coords["lon"], model, month)
                try:
                    data = fetch_json(client, url, **retry)
                    if "hourly" not in data:
                        raise ValueError("response has no hourly data")
                    save_raw(path, url, data, dt.datetime.now(dt.timezone.utc))
                    print(f"saved  {path}")
                except Exception as error:
                    failures.append(f"{location}/{model}/{month:%Y-%m}: {error}")
                    print(f"FAILED {location}/{model}/{month:%Y-%m}: {error}", file=sys.stderr)
                time.sleep(pause)
    return failures


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: python -m pipeline.backfill_open_meteo YYYY-MM", file=sys.stderr)
        return 2
    today = dt.datetime.now(dt.timezone.utc).date()
    with httpx.Client(timeout=300, follow_redirects=True) as client:
        failures = backfill(client, month_start(argv[0]), today)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
