"""Tests for the failure cases that would silently corrupt or lose data."""

import datetime as dt
import gzip
import json

import httpx
import pytest

from pipeline import collect_forecasts as cf
from pipeline import shared

NOW = dt.datetime(2026, 12, 21, 12, 0, tzinfo=dt.UTC)
NWS_GRID_URL = "https://api.weather.gov/gridpoints/XXX/1,1"


def good_response(request: httpx.Request) -> httpx.Response:
    if request.url.path.startswith("/points/"):
        return httpx.Response(200, json={"properties": {"forecastGridData": NWS_GRID_URL}})
    if request.url.host == "api.weather.gov":
        return httpx.Response(200, json={"properties": {"temperature": {"values": []}}})
    return httpx.Response(200, json={"hourly": {"time": []}})


def client_with(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.fixture(autouse=True)
def temp_raw_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(cf, "RAW_DIR", tmp_path / "raw")


def saved_files():
    return sorted(cf.RAW_DIR.rglob("*.json.gz"))


def saved_sources():
    """The source folder of each saved file, e.g. ["nws", "open_meteo", ...]."""
    return [path.relative_to(cf.RAW_DIR).parts[0] for path in saved_files()]


def test_collects_every_source_for_every_location():
    failures = cf.collect(client_with(good_response), NOW, first_wait=0)
    assert failures == []
    assert len(saved_files()) == len(cf.LOCATIONS) * len(cf.SOURCES)


def test_rerun_same_day_does_not_refetch_or_overwrite():
    cf.collect(client_with(good_response), NOW, first_wait=0)
    before = {path: path.read_bytes() for path in saved_files()}

    def must_not_be_called(request):
        raise AssertionError(f"unexpected request {request.url}")

    failures = cf.collect(client_with(must_not_be_called), NOW, first_wait=0)
    assert failures == []
    assert {path: path.read_bytes() for path in saved_files()} == before


def test_evening_run_in_new_york_belongs_to_next_utc_day():
    eastern = dt.timezone(dt.timedelta(hours=-5))
    assert cf.collection_day(dt.datetime(2026, 12, 20, 20, 0, tzinfo=eastern)) == dt.date(2026, 12, 21)


def test_naive_time_is_rejected():
    with pytest.raises(ValueError):
        cf.collection_day(dt.datetime(2026, 12, 20, 20, 0))


def test_server_error_is_retried_then_saved():
    calls = {"count": 0}

    def flaky(request):
        if request.url.host == "api.open-meteo.com":
            calls["count"] += 1
            if calls["count"] <= 2:
                return httpx.Response(503)
        return good_response(request)

    failures = cf.collect(client_with(flaky), NOW, first_wait=0)
    assert failures == []
    assert calls["count"] == 2 + len(cf.LOCATIONS)


def test_failed_source_writes_no_file_and_others_still_save():
    def nws_down(request):
        if request.url.host == "api.weather.gov":
            return httpx.Response(500)
        return good_response(request)

    failures = cf.collect(client_with(nws_down), NOW, first_wait=0)
    assert len(failures) == len(cf.LOCATIONS)
    assert all(f.startswith("nws/") for f in failures)
    assert saved_sources() == ["open_meteo"] * len(cf.LOCATIONS)


def test_client_error_is_not_retried():
    calls = {"count": 0}

    def bad_request(request):
        calls["count"] += 1
        return httpx.Response(400)

    with pytest.raises(httpx.HTTPStatusError):
        shared.fetch_json(client_with(bad_request), "https://api.open-meteo.com/x", first_wait=0)
    assert calls["count"] == 1


def test_nws_response_without_forecast_is_rejected():
    def empty_grid(request):
        if request.url.host == "api.weather.gov" and not request.url.path.startswith("/points/"):
            return httpx.Response(200, json={"properties": {}})
        return good_response(request)

    failures = cf.collect(client_with(empty_grid), NOW, first_wait=0)
    assert len(failures) == len(cf.LOCATIONS)
    assert "nws" not in saved_sources()


def test_saved_file_keeps_raw_response_with_fetch_time_and_url():
    cf.collect(client_with(good_response), NOW, first_wait=0)
    path = cf.raw_path("nws", "mount_baker", NOW.date())
    record = json.loads(gzip.decompress(path.read_bytes()))
    assert record["url"] == NWS_GRID_URL
    assert record["response"] == {"properties": {"temperature": {"values": []}}}
    assert dt.datetime.fromisoformat(record["fetched_at_utc"]).tzinfo is not None
