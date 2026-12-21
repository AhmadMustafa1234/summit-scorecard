"""Tests for observation collection: day splitting, reruns and gaps."""

import datetime as dt
import gzip

import httpx
import pytest

from pipeline import collect_observations as co

HEADER = "station,valid,tmpf,sknt,gust,p01i"
IEM_CSV = (
    "\n".join(
        [
            HEADER,
            "MWN,2026-12-17 22:53,10.40,74.00,89.00,0.00",
            "MWN,2026-12-17 23:53,8.60,70.00,M,T",
            "MWN,2026-12-18 00:53,6.80,68.00,79.00,0.01",
        ]
    )
    + "\n"
)
TODAY = dt.date(2026, 12, 19)


@pytest.fixture(autouse=True)
def temp_raw_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(co, "RAW_DIR", tmp_path / "iem_asos")


def client_returning(text, calls):
    def handler(request):
        calls.append(str(request.url))
        return httpx.Response(200, text=text)

    return httpx.Client(transport=httpx.MockTransport(handler))


def read(path):
    return gzip.decompress(path.read_bytes()).decode()


def test_rows_are_split_by_utc_day_and_kept_unchanged():
    failures = co.collect(client_returning(IEM_CSV, []), dt.date(2026, 12, 17), TODAY, first_wait=0)
    assert failures == []
    day17 = read(co.raw_path("MWN", dt.date(2026, 12, 17))).splitlines()
    day18 = read(co.raw_path("MWN", dt.date(2026, 12, 18))).splitlines()
    assert day17 == [HEADER, "MWN,2026-12-17 22:53,10.40,74.00,89.00,0.00", "MWN,2026-12-17 23:53,8.60,70.00,M,T"]
    assert day18 == [HEADER, "MWN,2026-12-18 00:53,6.80,68.00,79.00,0.01"]


def test_today_is_never_saved_because_it_is_unfinished():
    url = co.iem_url("MWN", dt.date(2026, 12, 17), TODAY - dt.timedelta(days=1))
    assert "day2=19" in url  # end is exclusive at IEM, so this stops at the 18th
    text = IEM_CSV + "MWN,2026-12-19 00:53,5.00,60.00,M,0.00\n"
    co.collect(client_returning(text, []), dt.date(2026, 12, 17), TODAY, first_wait=0)
    assert not co.raw_path("MWN", TODAY).exists()


def test_rerun_skips_saved_days_without_a_request():
    co.collect(client_returning(IEM_CSV, []), dt.date(2026, 12, 17), TODAY, first_wait=0)
    calls = []
    failures = co.collect(client_returning("must not be used", calls), dt.date(2026, 12, 17), TODAY, first_wait=0)
    assert failures == [] and calls == []


def test_only_missing_days_are_requested():
    co.save_day(co.raw_path("MWN", dt.date(2026, 12, 17)), HEADER, ["MWN,2026-12-17 22:53,1,1,1,0"])
    calls = []
    co.collect(client_returning(IEM_CSV, calls), dt.date(2026, 12, 17), TODAY, first_wait=0)
    assert "day1=18" in calls[0]
    assert read(co.raw_path("MWN", dt.date(2026, 12, 17))).splitlines()[1] == "MWN,2026-12-17 22:53,1,1,1,0"


def test_day_with_no_reports_is_not_saved_as_empty_file():
    co.collect(client_returning(IEM_CSV, []), dt.date(2026, 12, 16), TODAY, first_wait=0)
    assert not co.raw_path("MWN", dt.date(2026, 12, 16)).exists()


def test_unexpected_response_is_a_failure_and_saves_nothing():
    failures = co.collect(client_returning("<html>error</html>", []), dt.date(2026, 12, 17), TODAY, first_wait=0)
    assert failures and not list(co.RAW_DIR.rglob("*.gz"))
