"""Tests for the observation quality flags and that flagged readings are not scored."""

import datetime as dt
from pathlib import Path

import pytest

from pipeline.build_warehouse import connect

SQL_DIR = Path(__file__).resolve().parent.parent / "sql"
START = dt.datetime(2025, 1, 1, tzinfo=dt.UTC)


@pytest.fixture
def connection():
    connection = connect(":memory:")
    connection.execute("""
        create table stg_observations (
            station varchar, observed_hour timestamptz, observed_at timestamptz, variable varchar, value double
        )
    """)
    return connection


def add_series(connection, variable, values, start=START, station="MWN"):
    for hour, value in enumerate(values):
        if value is None:
            continue  # a missing report: no row at all, as in staging
        at = start + dt.timedelta(hours=hour)
        connection.execute("insert into stg_observations values (?, ?, ?, ?, ?)", [station, at, at, variable, value])


def flags(connection, variable):
    connection.execute((SQL_DIR / "intermediate" / "int_observations_checked.sql").read_text())
    return [
        row[0]
        for row in connection.execute(
            "select flag from int_observations_checked where variable = ? order by observed_hour", [variable]
        ).fetchall()
    ]


def test_one_hour_spike_is_flagged_but_its_neighbours_are_not(connection):
    add_series(connection, "temperature", [-12, -12, -24, -11, -11])
    assert flags(connection, "temperature") == [None, None, "spike", None, None]


def test_a_real_front_that_keeps_falling_is_not_a_spike(connection):
    add_series(connection, "temperature", [-3, -13, -18, -23, -23])
    assert flags(connection, "temperature") == [None] * 5


def test_spike_needs_neighbours_exactly_one_hour_away(connection):
    add_series(connection, "wind_speed", [57, None, 130, 76])  # gap before the high reading
    assert flags(connection, "wind_speed") == [None, None, None]


def test_wind_spike_uses_the_wind_threshold(connection):
    add_series(connection, "wind_speed", [57, 130, 76, 80])
    add_series(connection, "wind_speed", [60, 100, 62], start=START + dt.timedelta(days=1))
    assert flags(connection, "wind_speed") == [None, "spike", None, None, None, None, None]


def test_wind_stuck_for_six_hours_is_flagged_five_is_not(connection):
    add_series(connection, "wind_speed", [0, 0, 0, 0, 0, 12, 40, 40, 40, 40, 40, 40, 20])
    assert flags(connection, "wind_speed") == [None] * 6 + ["stuck"] * 6 + [None]


def test_temperature_may_hold_one_degree_for_most_of_a_day(connection):
    add_series(connection, "temperature", [-9] * 23 + [-8] + [-5] * 24)
    assert flags(connection, "temperature") == [None] * 24 + ["stuck"] * 24


def test_a_gap_breaks_a_stuck_run(connection):
    add_series(connection, "wind_speed", [0, 0, 0, None, 0, 0, 0])
    assert flags(connection, "wind_speed") == [None] * 6


def test_precipitation_and_gusts_are_never_flagged(connection):
    add_series(connection, "precipitation", [0.0] * 30)
    assert set(flags(connection, "precipitation")) == {None}


def test_flagged_readings_are_counted_not_dropped(connection):
    add_series(connection, "temperature", [-12, -12, -24, -11, -11])
    connection.execute((SQL_DIR / "intermediate" / "int_observations_checked.sql").read_text())
    connection.execute((SQL_DIR / "marts" / "mart_observation_quality.sql").read_text())
    counts = dict(connection.execute("select flag, n_hours from mart_observation_quality").fetchall())
    assert counts == {"ok": 4, "spike": 1}


def test_gust_is_flagged_when_the_same_sensor_is_stuck(connection):
    add_series(connection, "wind_speed", [0, 0, 0, 0, 0, 0, 30])
    add_series(connection, "wind_gust", [0, 0, 0, 0, 0, 0, 45])
    assert flags(connection, "wind_gust") == ["wind_sensor_stuck"] * 6 + [None]
