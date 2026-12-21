"""Observation collector for summit weather stations (Iowa Environmental Mesonet).

Saves routine hourly METAR reports as one gzipped CSV per station per UTC
day: data/raw/iem_asos/<station>/<YYYY-MM-DD>.csv.gz. Rows are kept exactly
as IEM returns them.

Unlike forecasts, observations can be fetched later, so this collector
backfills. Only finished UTC days are saved (never today), and days that
already have a file are skipped, so reruns never duplicate or overwrite.

Run:  uv run python -m pipeline.collect_observations            # last 7 days
      uv run python -m pipeline.collect_observations 2024-01-01  # backfill from a date
"""

import csv
import datetime as dt
import gzip
import io
import sys
from pathlib import Path

import httpx

from pipeline.collect_forecasts import LOCATIONS, fetch_text

RAW_DIR = Path("data/raw/iem_asos")

# IEM station ids drop the leading K of the ICAO id (KMWN -> MWN).
STATIONS = sorted({location["obs_station"] for location in LOCATIONS.values() if location["obs_station"]})

# tmpf: air temperature (F). sknt: sustained wind (knots). gust: gust (knots).
# p01i: precipitation in the past hour (inches). "M" means missing, "T" trace.
VARIABLES = ["tmpf", "sknt", "gust", "p01i"]

DEFAULT_DAYS_BACK = 7


def iem_url(station: str, start: dt.date, end: dt.date) -> str:
    """URL for routine hourly reports from start up to and including end, in UTC."""
    after_end = end + dt.timedelta(days=1)  # IEM's end date is exclusive
    data = "".join(f"&data={variable}" for variable in VARIABLES)
    return (
        "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py"
        f"?station={station}{data}&tz=Etc/UTC&format=onlycomma&missing=M&trace=T"
        "&report_type=3"
        f"&year1={start.year}&month1={start.month}&day1={start.day}"
        f"&year2={after_end.year}&month2={after_end.month}&day2={after_end.day}"
    )


def split_by_day(csv_text: str) -> tuple[str, dict[dt.date, list[str]]]:
    """Split IEM's CSV into its header line and the raw lines for each UTC day.

    The `valid` column looks like "2026-12-17 00:53"; its first 10
    characters are the UTC date because we request tz=Etc/UTC.
    """
    lines = csv_text.strip().splitlines()
    header = lines[0]
    if "valid" not in header.split(","):
        raise ValueError(f"unexpected IEM header: {header!r}")
    valid_column = header.split(",").index("valid")
    days: dict[dt.date, list[str]] = {}
    for line in lines[1:]:
        valid = next(csv.reader([line]))[valid_column]
        day = dt.date.fromisoformat(valid[:10])
        days.setdefault(day, []).append(line)
    return header, days


def raw_path(station: str, day: dt.date) -> Path:
    return RAW_DIR / station / f"{day.isoformat()}.csv.gz"


def save_day(path: Path, header: str, lines: list[str]) -> None:
    """Write via a temp file and rename, so a crash never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_bytes(gzip.compress(("\n".join([header, *lines]) + "\n").encode()))
    temp.rename(path)


def collect(client: httpx.Client, start: dt.date, today: dt.date, **retry) -> list[str]:
    """Save every finished day from start to yesterday. Returns failures."""
    end = today - dt.timedelta(days=1)
    failures = []
    for station in STATIONS:
        missing = [
            start + dt.timedelta(days=offset)
            for offset in range((end - start).days + 1)
            if not raw_path(station, start + dt.timedelta(days=offset)).exists()
        ]
        if not missing:
            print(f"skip   {station}: all days from {start} to {end} already saved")
            continue
        try:
            text = fetch_text(client, iem_url(station, min(missing), max(missing)), **retry)
            header, days = split_by_day(text)
        except Exception as error:
            failures.append(f"iem_asos/{station}: {error}")
            print(f"FAILED iem_asos/{station}: {error}", file=sys.stderr)
            continue
        saved = 0
        for day in missing:
            if day in days:
                save_day(raw_path(station, day), header, days[day])
                saved += 1
        no_data = len(missing) - saved
        print(f"saved  {station}: {saved} days ({no_data} days had no reports and were not saved)")
    return failures


def main(argv: list[str]) -> int:
    today = dt.datetime.now(dt.timezone.utc).date()
    if argv:
        start = dt.date.fromisoformat(argv[0])
    else:
        start = today - dt.timedelta(days=DEFAULT_DAYS_BACK)
    with httpx.Client(timeout=300, follow_redirects=True) as client:
        failures = collect(client, start, today)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
