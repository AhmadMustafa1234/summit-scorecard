"""Tests for the Open-Meteo backfill: month boundaries and reruns."""

import datetime as dt

import httpx
import pytest

from pipeline import backfill_open_meteo as bf


@pytest.fixture(autouse=True)
def temp_raw_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(bf, "RAW_DIR", tmp_path / "raw")


def client_counting(calls):
    def handler(request):
        calls.append(str(request.url))
        return httpx.Response(200, json={"hourly": {"time": []}})

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_current_month_is_never_included():
    months = bf.finished_months(dt.date(2026, 11, 15), dt.date(2026, 12, 21))
    assert months == [dt.date(2026, 11, 1)]


def test_months_cross_year_boundary():
    months = bf.finished_months(dt.date(2024, 11, 1), dt.date(2025, 2, 1))
    assert months == [dt.date(2024, 11, 1), dt.date(2024, 12, 1), dt.date(2025, 1, 1)]


def test_february_in_leap_year_ends_on_29th():
    assert bf.month_end(dt.date(2024, 2, 1)) == dt.date(2024, 2, 29)
    url = bf.month_url("previous_runs", 1, 2, "gfs_seamless", dt.date(2024, 2, 1))
    assert "start_date=2024-02-01&end_date=2024-02-29" in url


def test_previous_runs_url_asks_for_every_variable_at_every_lead():
    url = bf.month_url("previous_runs", 1, 2, "gfs_seamless", dt.date(2024, 2, 1))
    assert url.startswith("https://previous-runs-api.open-meteo.com/")
    for variable in ["temperature_2m", "wind_speed_10m", "wind_gusts_10m", "precipitation"]:
        for lead in range(1, 8):
            assert f"{variable}_previous_day{lead}" in url


def test_historical_url_asks_for_pressure_levels_without_leads():
    url = bf.month_url("historical", 1, 2, "gfs_seamless", dt.date(2024, 2, 1))
    assert url.startswith("https://historical-forecast-api.open-meteo.com/")
    assert "wind_speed_800hPa" in url and "temperature_700hPa" in url
    assert "previous_day" not in url


def test_datasets_are_saved_in_separate_folders():
    month = dt.date(2024, 2, 1)
    assert (
        bf.raw_path("previous_runs", "mount_washington", "gfs_seamless", month).parts[-4] == "open_meteo_previous_runs"
    )
    assert bf.raw_path("historical", "mount_washington", "gfs_seamless", month).parts[-4] == "open_meteo_historical"


def test_rerun_requests_nothing_new():
    first, today = dt.date(2026, 10, 1), dt.date(2026, 12, 21)
    calls = []
    assert bf.backfill(client_counting(calls), "historical", first, today, pause=0, first_wait=0) == []
    expected = len(bf.BACKFILL_LOCATIONS) * len(bf.OPEN_METEO_MODELS) * 2  # Oct and Nov
    assert len(calls) == expected
    calls.clear()
    bf.backfill(client_counting(calls), "historical", first, today, pause=0, first_wait=0)
    assert calls == []


def test_each_location_starts_at_its_own_first_month_of_observations():
    first, today = dt.date(2025, 10, 1), dt.date(2026, 1, 10)
    calls = []
    bf.backfill(client_counting(calls), "historical", first, today, pause=0, first_wait=0)
    camp_muir_months = sorted({url.split("start_date=")[1][:7] for url in calls if "lat" in url and "46.83" in url})
    assert camp_muir_months == ["2025-12"]  # not Oct or Nov 2025: no Camp Muir observations then
