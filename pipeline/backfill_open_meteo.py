"""Backfill of past Open-Meteo forecasts, one file per finished month.

Two datasets, saved at data/raw/open_meteo_<dataset>/<location>/<model>/<YYYY-MM>.json.gz
in the same wrapper as the daily collector (fetched_at_utc, url, response):

- previous_runs: surface variables at fixed leads. `<variable>_previous_dayN`
  is the value the model forecast N days (N x 24 h) before the valid time.
  Pressure levels are not offered with lead offsets.
- historical: surface and pressure-level variables from the first hours of
  each model run (about lead 0). No lead times, but it shows which vertical
  level best matches summit observations.

Months already saved are skipped, so reruns are safe. The current month is
never saved because it is unfinished.

Run:  uv run python -m pipeline.backfill_open_meteo previous_runs 2024-01
      uv run python -m pipeline.backfill_open_meteo historical 2024-01
"""

import datetime as dt
import sys
import time
from pathlib import Path

import httpx

from pipeline.collect_forecasts import OPEN_METEO_MODELS, SURFACE_VARIABLES
from pipeline.shared import LOCATIONS, fetch_json, save_raw

RAW_DIR = Path("data/raw")

# Only locations with observations to verify against, each from the first
# month its observations exist. Open-Meteo keeps this archive, so others can be
# backfilled later without losing anything.
BACKFILL_LOCATIONS = {
    "mount_washington": dt.date(2024, 1, 1),  # IEM KMWN
    "camp_muir": dt.date(2025, 12, 1),  # Synoptic MU101, Open Access year from 2025-12-21
}
# More models for the past-forecast scorecard at Mount Washington only. Each was
# probed on 2026-12-21 (DATA_SOURCES.md): archive start dates differ, from
# 2024-01 (JMA) to 2025-02 (AIFS), and some stop short of 7 days ahead. Not
# collected daily; the main three are.
EXTRA_PREVIOUS_RUNS_MODELS = {
    "mount_washington": [
        "jma_seamless",
        "icon_seamless",
        "cma_grapes_global",
        "ukmo_seamless",
        "ncep_nbm_conus",
        "ecmwf_aifs025_single",
    ],
}
LEAD_DAYS = range(1, 8)
PAUSE_SECONDS = 2  # be polite to the free API between requests
# Some month requests hang on the server for minutes (seen 2026-12-21). Fail fast
# and move on; a rerun fetches only the months still missing.
REQUEST_TIMEOUT_SECONDS = 90
ATTEMPTS = 2

# 850-700 hPa brackets Mount Washington (about 800 hPa) and Camp Muir (about 700 hPa).
HISTORICAL_PRESSURE_VARIABLES = [
    f"{variable}_{level}hPa" for variable in ["temperature", "wind_speed"] for level in [850, 800, 700]
]

DATASETS = {
    "previous_runs": {
        "base_url": "https://previous-runs-api.open-meteo.com/v1/forecast",
        "variables": [f"{variable}_previous_day{lead}" for variable in SURFACE_VARIABLES for lead in LEAD_DAYS],
    },
    "historical": {
        "base_url": "https://historical-forecast-api.open-meteo.com/v1/forecast",
        "variables": SURFACE_VARIABLES + HISTORICAL_PRESSURE_VARIABLES,
    },
}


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


def month_url(dataset: str, lat: float, lon: float, model: str, month: dt.date) -> str:
    settings = DATASETS[dataset]
    hourly = ",".join(settings["variables"])
    return (
        f"{settings['base_url']}"
        f"?latitude={lat}&longitude={lon}&hourly={hourly}&models={model}"
        f"&start_date={month.isoformat()}&end_date={month_end(month).isoformat()}&timezone=UTC"
    )


def raw_path(dataset: str, location: str, model: str, month: dt.date) -> Path:
    return RAW_DIR / f"open_meteo_{dataset}" / location / model / f"{month:%Y-%m}.json.gz"


def backfill(
    client: httpx.Client, dataset: str, first: dt.date, today: dt.date, pause: float = PAUSE_SECONDS, **retry
) -> list[str]:
    failures = []
    for location, observations_start in BACKFILL_LOCATIONS.items():
        coords = LOCATIONS[location]
        extra = EXTRA_PREVIOUS_RUNS_MODELS.get(location, []) if dataset == "previous_runs" else []
        for model in OPEN_METEO_MODELS + extra:
            for month in finished_months(max(first, observations_start), today):
                path = raw_path(dataset, location, model, month)
                if path.exists():
                    continue
                url = month_url(dataset, coords["lat"], coords["lon"], model, month)
                try:
                    data = fetch_json(client, url, **retry)
                    if "hourly" not in data:
                        raise ValueError("response has no hourly data")
                    save_raw(path, url, data, dt.datetime.now(dt.UTC))
                    print(f"saved  {path}")
                except Exception as error:
                    failures.append(f"{location}/{model}/{month:%Y-%m}: {error}")
                    print(f"FAILED {location}/{model}/{month:%Y-%m}: {error}", file=sys.stderr)
                time.sleep(pause)
    return failures


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[0] not in DATASETS:
        print(f"usage: python -m pipeline.backfill_open_meteo {{{'|'.join(DATASETS)}}} YYYY-MM", file=sys.stderr)
        return 2
    dataset, first_month = argv
    today = dt.datetime.now(dt.UTC).date()
    with httpx.Client(timeout=REQUEST_TIMEOUT_SECONDS, follow_redirects=True) as client:
        failures = backfill(client, dataset, month_start(first_month), today, attempts=ATTEMPTS)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
