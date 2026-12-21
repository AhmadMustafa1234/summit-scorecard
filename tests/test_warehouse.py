"""Tests for the SQL models, run on tiny hand-made raw files.

Each test writes a small project folder (reference files and raw data),
builds the warehouse from it in memory, and checks one rule that would
otherwise break silently: interval expansion, hour rounding, unit
conversion, negative leads, unit switches, time zones.
"""

import datetime as dt
import gzip
import json
import shutil
from pathlib import Path

import pytest

from pipeline.build_warehouse import build, connect, run_data_tests

REPO = Path(__file__).resolve().parent.parent
SQL_DIR = REPO / "sql"
ISSUED = "2026-12-20T12:00:00+00:00"


def write_gz(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(gzip.compress(text.encode()))


def wrapped(response: dict) -> str:
    return json.dumps({"fetched_at_utc": ISSUED, "url": "https://example", "response": response})


def nws_response(temperature_values, unit="wmoUnit:degC"):
    return {
        "properties": {
            "updateTime": ISSUED,
            "temperature": {"uom": unit, "values": temperature_values},
            "windSpeed": {"uom": "wmoUnit:km_h-1", "values": []},
            "windGust": {"uom": "wmoUnit:km_h-1", "values": []},
            "probabilityOfPrecipitation": {"uom": "wmoUnit:percent", "values": []},
        }
    }


def open_meteo_response(times, temperatures):
    return {
        "hourly_units": {"time": "iso8601", "temperature_2m_gfs_seamless": "°C"},
        "hourly": {"time": times, "temperature_2m_gfs_seamless": temperatures},
    }


def previous_runs_response(times, temperatures):
    return {
        "hourly_units": {"time": "iso8601", "temperature_2m_previous_day1": "°C"},
        "hourly": {"time": times, "temperature_2m_previous_day1": temperatures},
    }


def historical_response(times, temperatures, winds_800hpa):
    return {
        "hourly_units": {"time": "iso8601", "temperature_2m": "°C", "wind_speed_800hPa": "km/h"},
        "hourly": {"time": times, "temperature_2m": temperatures, "wind_speed_800hPa": winds_800hpa},
    }


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A minimal project with one file per source. Tests overwrite what they need.
    The build reads paths relative to the current folder, so we move into it."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data/reference").mkdir(parents=True)
    shutil.copy(REPO / "data/reference/locations.csv", tmp_path / "data/reference/locations.csv")
    (tmp_path / "data/reference/known_gaps.csv").write_text("station,gap_start,gap_end,reason\n")
    raw = tmp_path / "data/raw"
    write_gz(
        raw / "iem_asos/MWN/2026-12-20.csv.gz",
        "station,valid,tmpf,sknt,gust,p01i\nMWN,2026-12-20 12:53,32.00,10.00,M,M\n",
    )
    write_gz(
        raw / "nws/mount_washington/2026-12-20.json.gz",
        wrapped(nws_response([{"validTime": "2026-12-20T13:00:00+00:00/PT1H", "value": 0.0}])),
    )
    write_gz(
        raw / "open_meteo/mount_washington/2026-12-20.json.gz",
        wrapped(open_meteo_response(["2026-12-20T13:00"], [1.0])),
    )
    write_gz(
        raw / "open_meteo_previous_runs/mount_washington/gfs_seamless/2026-11.json.gz",
        wrapped(previous_runs_response(["2026-11-01T00:00"], [1.0])),
    )
    write_gz(
        raw / "open_meteo_historical/mount_washington/gfs_seamless/2026-11.json.gz",
        wrapped(historical_response(["2026-11-01T00:00"], [1.0], [20.0])),
    )
    return tmp_path


def build_in_memory():
    """Build from the current folder, which the `project` fixture has moved into."""
    connection = connect(":memory:")
    build(connection, SQL_DIR)
    return connection


def rows(connection, query):
    return connection.execute(query).fetchall()


def test_nws_interval_is_expanded_to_one_row_per_hour(project):
    write_gz(
        project / "data/raw/nws/mount_washington/2026-12-20.json.gz",
        wrapped(
            nws_response(
                [
                    {"validTime": "2026-12-20T13:00:00+00:00/PT5H", "value": -3.0},
                    {"validTime": "2026-12-20T18:00:00+00:00/P1DT2H", "value": -4.0},
                ]
            )
        ),
    )
    connection = build_in_memory()
    result = rows(
        connection,
        "select value, count(*), min(valid_at), max(valid_at) from stg_forecasts_nws "
        "group by value order by value desc",
    )
    (v1, n1, first1, last1), (v2, n2, _, last2) = result
    assert (v1, n1, first1.hour, last1.hour) == (-3.0, 5, 13, 17)
    assert (v2, n2, last2.day, last2.hour) == (-4.0, 26, 21, 19)


def test_observation_is_rounded_to_nearest_hour_and_converted(project):
    write_gz(
        project / "data/raw/iem_asos/MWN/2026-12-20.csv.gz",
        "\n".join(
            [
                "station,valid,tmpf,sknt,gust,p01i",
                "MWN,2026-12-20 12:53,32.00,10.00,M,T",
                "MWN,2026-12-20 14:20,50.00,M,M,0.10",
            ]
        )
        + "\n",
    )
    connection = build_in_memory()
    result = dict(
        ((str(hour.time()), variable), round(value, 3))
        for hour, variable, value in rows(connection, "select observed_hour, variable, value from stg_observations")
    )
    assert result == {
        ("13:00:00", "temperature"): 0.0,  # 32 °F, 12:53 rounds up to 13:00
        ("13:00:00", "wind_speed"): 18.52,  # 10 kt
        ("14:00:00", "temperature"): 10.0,  # 50 °F, 14:20 rounds down to 14:00
    }  # "M" values are dropped; p01i is not loaded (always 0.00 at KMWN)


def test_a_series_stuck_on_one_value_for_a_month_fails_a_data_test(project):
    # The check that would have caught KMWN's precipitation: 0.00 for years.
    lines = ["station,valid,tmpf,sknt,gust,p01i"]
    for day in range(1, 32):
        lines += [f"MWN,2026-10-{day:02d} 11:53,30.00,20.00,M,M", f"MWN,2026-10-{day:02d} 12:53,30.00,25.00,M,M"]
    write_gz(project / "data/raw/iem_asos/MWN/2026-10-01.csv.gz", "\n".join(lines) + "\n")
    (project / "data/raw/iem_asos/MWN/2026-12-20.csv.gz").unlink()
    failures = run_data_tests(build_in_memory(), SQL_DIR)
    assert [row[1] for row in failures["constant_observation_series"]] == ["temperature"]


def test_two_reports_in_one_hour_keep_the_closest(project):
    write_gz(
        project / "data/raw/iem_asos/MWN/2026-12-20.csv.gz",
        "\n".join(
            [
                "station,valid,tmpf,sknt,gust,p01i",
                "MWN,2026-12-20 12:40,41.00,M,M,M",
                "MWN,2026-12-20 12:56,50.00,M,M,M",
            ]
        )
        + "\n",
    )
    connection = build_in_memory()
    assert rows(connection, "select value from stg_observations") == [(10.0,)]
    assert run_data_tests(connection, SQL_DIR) == {}


def test_values_valid_before_issue_time_are_not_forecasts(project):
    write_gz(
        project / "data/raw/open_meteo/mount_washington/2026-12-20.json.gz",
        wrapped(open_meteo_response(["2026-12-20T11:00", "2026-12-20T12:00", "2026-12-21T12:00"], [1.0, 2.0, 3.0])),
    )
    connection = build_in_memory()
    result = rows(
        connection,
        "select value, lead_days from fct_forecasts "
        "where dataset = 'daily_pull' and source = 'open_meteo' order by value",
    )
    assert result == [(2.0, 0), (3.0, 1)]


def test_pair_error_is_forecast_minus_observed(project):
    connection = build_in_memory()
    result = rows(
        connection,
        "select source, forecast_value, observed_value, error from fct_forecast_observation_pairs "
        "where variable = 'temperature' order by source",
    )
    assert result == [("nws", 0.0, 0.0, 0.0), ("open_meteo", 1.0, 0.0, 1.0)]


def test_flagged_observation_is_not_scored(project):
    # 12:53 rounds to 13:00, the hour both forecasts are valid for. 14 °F (-10 °C)
    # between two 32 °F (0 °C) hours is a one-hour spike, so nothing pairs with it.
    write_gz(
        project / "data/raw/iem_asos/MWN/2026-12-20.csv.gz",
        "station,valid,tmpf,sknt,gust,p01i\n"
        "MWN,2026-12-20 11:53,32.00,10.00,M,M\n"
        "MWN,2026-12-20 12:53,14.00,10.00,M,M\n"
        "MWN,2026-12-20 13:53,32.00,10.00,M,M\n",
    )
    connection = build_in_memory()
    assert rows(connection, "select count(*) from fct_forecast_observation_pairs where variable = 'temperature'") == [
        (0,)
    ]
    quality = rows(connection, "select flag, n_hours from mart_observation_quality where variable = 'temperature'")
    assert sorted(quality) == [("ok", 2), ("spike", 1)]


def test_source_switching_units_fails_a_data_test(project):
    write_gz(
        project / "data/raw/nws/mount_washington/2026-12-20.json.gz",
        wrapped(nws_response([{"validTime": "2026-12-20T13:00:00+00:00/PT1H", "value": 32.0}], unit="wmoUnit:degF")),
    )
    failures = run_data_tests(build_in_memory(), SQL_DIR)
    assert list(failures) == ["forecast_units_expected"]


def test_unrecognised_open_meteo_series_fails_a_data_test(project):
    response = open_meteo_response(["2026-12-20T13:00"], [1.0])
    response["hourly"]["snow_depth_gfs_seamless"] = [0.5]
    response["hourly_units"]["snow_depth_gfs_seamless"] = "m"
    write_gz(project / "data/raw/open_meteo/mount_washington/2026-12-20.json.gz", wrapped(response))
    failures = run_data_tests(build_in_memory(), SQL_DIR)
    assert "open_meteo_series_recognised" in failures


def test_impossible_observation_fails_a_data_test(project):
    write_gz(
        project / "data/raw/iem_asos/MWN/2026-12-20.csv.gz",
        "station,valid,tmpf,sknt,gust,p01i\nMWN,2026-12-20 12:53,150.00,M,M,M\n",
    )
    failures = run_data_tests(build_in_memory(), SQL_DIR)
    assert list(failures) == ["observations_within_physical_limits"]


def test_unlisted_gap_fails_and_listed_gap_passes(project):
    write_gz(
        project / "data/raw/iem_asos/MWN/2026-12-20.csv.gz",
        "\n".join(
            [
                "station,valid,tmpf,sknt,gust,p01i",
                "MWN,2026-12-20 00:53,32.00,M,M,M",
                "MWN,2026-12-20 10:53,32.00,M,M,M",
            ]
        )
        + "\n",
    )
    assert list(run_data_tests(build_in_memory(), SQL_DIR)) == ["unexplained_observation_gaps"]
    with (project / "data/reference/known_gaps.csv").open("a") as file:
        file.write("MWN,2026-12-20T01:00:00+00:00,2026-12-20T11:00:00+00:00,test gap\n")
    assert run_data_tests(build_in_memory(), SQL_DIR) == {}


def test_late_evening_utc_observation_counts_on_its_utc_day(project):
    # 23:53 UTC rounds to 00:00 the next UTC day. Under a US session time zone
    # a date cast would put it on the 20th; the build forces UTC.
    write_gz(
        project / "data/raw/iem_asos/MWN/2026-12-20.csv.gz",
        "station,valid,tmpf,sknt,gust,p01i\nMWN,2026-12-20 23:53,32.00,M,M,M\n",
    )
    connection = build_in_memory()
    assert rows(connection, "select cast(observed_hour as date) from stg_observations") == [(dt.date(2026, 12, 21),)]


def test_historical_rows_are_lead_zero_with_their_level(project):
    connection = build_in_memory()
    result = rows(
        connection,
        "select level, variable, lead_days, value from fct_forecasts where dataset = 'historical' order by level",
    )
    assert result == [("800hPa", "wind_speed", 0, 20.0), ("surface", "temperature", 0, 1.0)]


def synoptic_response(station, times, series, units=None):
    units = units or {"air_temp": "Celsius", "wind_speed": "m/s", "wind_gust": "m/s"}
    return {"UNITS": units, "STATION": [{"STID": station, "OBSERVATIONS": {"date_time": times, **series}}]}


def test_synoptic_observations_are_converted_and_gaps_in_sensors_are_fine(project):
    write_gz(
        project / "data/raw/synoptic/MU101/2026-12-20.json.gz",
        wrapped(
            synoptic_response(
                "MU101",
                ["2026-12-20T12:00:00Z", "2026-12-20T13:00:00Z"],
                {"air_temp_set_1": [-10.5, None], "wind_speed_set_1": [10.0, 5.0]},  # no gust sensor
            )
        ),
    )
    connection = build_in_memory()
    result = rows(
        connection,
        "select hour(observed_hour), variable, value from stg_observations where station = 'MU101' order by all",
    )
    assert result == [(12, "temperature", -10.5), (12, "wind_speed", 36.0), (13, "wind_speed", 18.0)]


def test_synoptic_unit_change_fails_a_data_test(project):
    write_gz(
        project / "data/raw/synoptic/MU101/2026-12-20.json.gz",
        wrapped(
            synoptic_response(
                "MU101",
                ["2026-12-20T12:00:00Z"],
                {"wind_speed_set_1": [10.0]},
                units={"wind_speed": "knots"},
            )
        ),
    )
    failures = run_data_tests(build_in_memory(), SQL_DIR)
    assert "synoptic_units_expected" in failures


def test_build_works_without_any_synoptic_files(project):
    # CI and fresh clones have no Synoptic files (they can't be committed).
    connection = build_in_memory()
    assert rows(connection, "select count(*) from stg_observations_synoptic") == [(0,)]
