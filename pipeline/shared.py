"""Helpers used by more than one collector.

- LOCATIONS: the summits, read from data/reference/locations.csv, the one
  reference file that both Python and SQL use.
- get_with_retries / fetch_json / fetch_text: HTTP GET with retries for
  temporary failures (network errors, 429, 5xx).
- save_raw: write an API response as gzipped JSON, wrapped with the URL and
  fetch time, without ever leaving half a file.
"""

import csv
import datetime as dt
import gzip
import json
import time
from pathlib import Path

import httpx

LOCATIONS_CSV = Path("data/reference/locations.csv")


def load_locations(path: Path = LOCATIONS_CSV) -> dict[str, dict]:
    """Locations keyed by name."""
    with path.open() as file:
        return {
            row["location"]: {
                "lat": float(row["lat"]),
                "lon": float(row["lon"]),
                "obs_station": row["obs_station"],
                "obs_source": row["obs_source"],
            }
            for row in csv.DictReader(file)
        }


LOCATIONS = load_locations()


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


def save_raw(path: Path, url: str, data: dict, fetched_at: dt.datetime) -> None:
    """Write via a temp file and rename, so a crash never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {"fetched_at_utc": fetched_at.isoformat(), "url": url, "response": data}
    temp = path.with_name(path.name + ".tmp")
    temp.write_bytes(gzip.compress(json.dumps(record).encode()))
    temp.rename(path)
