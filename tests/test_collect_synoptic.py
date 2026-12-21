"""Tests for Synoptic collection: day windows, response codes, reruns and token safety."""

import datetime as dt
import gzip
import json

import httpx
import pytest

from pipeline import collect_synoptic as cs

TODAY = dt.date(2026, 12, 21)
TOKEN = "secret-token-123"
OK = {"SUMMARY": {"RESPONSE_CODE": 1, "RESPONSE_MESSAGE": "OK"}, "STATION": [{"OBSERVATIONS": {}}]}
NO_DATA = {"SUMMARY": {"RESPONSE_CODE": 2, "RESPONSE_MESSAGE": "No stations found"}}
TOO_OLD = {"SUMMARY": {"RESPONSE_CODE": 403, "RESPONSE_MESSAGE": "does not have access to the requested history"}}


@pytest.fixture(autouse=True)
def temp_raw_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(cs, "RAW_DIR", tmp_path / "synoptic")
    monkeypatch.setattr(cs, "STATIONS", ["MU101"])


def client(respond, calls):
    def handler(request):
        calls.append(request.url)
        return respond(request)

    return httpx.Client(transport=httpx.MockTransport(handler))


def always(status, body):
    return lambda request: httpx.Response(status, json=body)


def saved_days():
    return sorted(path.name for path in (cs.RAW_DIR / "MU101").glob("*.json.gz"))


def test_saves_each_finished_day_untouched_and_never_today():
    failures = cs.collect(client(always(200, OK), []), TOKEN, TODAY, first_wait=0)
    assert failures == []
    assert saved_days() == [f"2026-12-{day}.json.gz" for day in range(15, 21)]
    record = json.loads(gzip.decompress(cs.raw_path("MU101", dt.date(2026, 12, 20)).read_bytes()))
    assert record["response"] == OK


def test_each_request_covers_one_whole_utc_day_and_carries_the_token():
    calls = []
    cs.collect(client(always(200, OK), calls), TOKEN, TODAY, first_wait=0)
    last = calls[-1]
    assert last.params["start"] == "202612200000" and last.params["end"] == "202612202359"
    assert last.params["obtimezone"] == "UTC" and last.params["token"] == TOKEN


def test_token_never_reaches_saved_files():
    cs.collect(client(always(200, OK), []), TOKEN, TODAY, first_wait=0)
    saved = gzip.decompress(cs.raw_path("MU101", dt.date(2026, 12, 20)).read_bytes()).decode()
    assert TOKEN not in saved


def test_token_never_reaches_failure_messages():
    # httpx's own error text includes the full URL, token and all.
    failures = cs.collect(client(always(401, {}), []), TOKEN, TODAY, first_wait=0)
    assert failures and all(TOKEN not in failure and "HTTP 401" in failure for failure in failures)


def test_rerun_skips_saved_days_without_a_request():
    cs.collect(client(always(200, OK), []), TOKEN, TODAY, first_wait=0)
    calls = []
    assert cs.collect(client(always(500, {}), calls), TOKEN, TODAY, first_wait=0) == []
    assert calls == []


def test_no_data_is_skipped_not_failed_so_it_is_asked_again_tomorrow():
    assert cs.collect(client(always(200, NO_DATA), []), TOKEN, TODAY, first_wait=0) == []
    assert saved_days() == []


def test_refused_history_fails_even_with_http_200():
    failures = cs.collect(client(always(200, TOO_OLD), []), TOKEN, TODAY, first_wait=0)
    assert len(failures) == cs.DAYS_BACK and "code 403" in failures[0]
    assert saved_days() == []


def test_one_failed_day_does_not_stop_the_others():
    def respond(request):
        if request.url.params["start"].startswith("20261217"):
            return httpx.Response(200, json=TOO_OLD)
        return httpx.Response(200, json=OK)

    failures = cs.collect(client(respond, []), TOKEN, TODAY, first_wait=0)
    assert len(failures) == 1 and "2026-12-17" in failures[0]
    assert len(saved_days()) == cs.DAYS_BACK - 1


def test_backfill_from_a_start_date_covers_every_finished_day():
    failures = cs.collect(client(always(200, OK), []), TOKEN, TODAY, start=dt.date(2026, 12, 1))
    assert failures == []
    assert saved_days()[0] == "2026-12-01.json.gz" and saved_days()[-1] == "2026-12-20.json.gz"
    assert len(saved_days()) == 20
