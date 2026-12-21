"""Tests for bias correction: train on 2024 only, apply to 2025 on, never leak."""

import datetime as dt
from pathlib import Path

import pytest

from pipeline.build_warehouse import connect

SQL_DIR = Path(__file__).resolve().parent.parent / "sql"
TRAIN = dt.datetime(2024, 6, 1, tzinfo=dt.UTC)
TEST = dt.datetime(2025, 6, 1, tzinfo=dt.UTC)


@pytest.fixture
def connection():
    connection = connect(":memory:")
    connection.execute("""
        create table fct_forecast_observation_pairs (
            source varchar, dataset varchar, location varchar, model varchar, level varchar,
            variable varchar, issued_at timestamptz, lead_days integer, valid_at timestamptz,
            station varchar, forecast_value double, observed_value double, error double
        )
    """)
    return connection


def add_pairs(connection, start, forecast_observed, variable="wind_speed"):
    for hour, (forecast, observed) in enumerate(forecast_observed):
        connection.execute(
            "insert into fct_forecast_observation_pairs values "
            "('open_meteo', 'historical', 'mount_washington', 'gfs_seamless', '800hPa', ?, null, 0, ?, 'MWN', ?, ?, ?)",
            [variable, start + dt.timedelta(hours=hour), forecast, observed, forecast - observed],
        )


def build_corrections(connection):
    connection.execute((SQL_DIR / "staging" / "macros.sql").read_text())
    for model in ["mart_correction_parameters", "fct_corrected_errors"]:
        connection.execute((SQL_DIR / "marts" / f"{model}.sql").read_text())


def errors_by_correction(connection):
    return dict(connection.execute("select correction, avg(error) from fct_corrected_errors group by all").fetchall())


def test_parameters_come_from_2024_only_and_never_see_the_test_period(connection):
    add_pairs(connection, TRAIN, [(10, 12), (20, 22)])  # 2024: 2 too low
    add_pairs(connection, TEST, [(10, 15), (20, 25)])  # 2025: 5 too low
    build_corrections(connection)
    assert connection.execute("select n_training_hours, mean_error from mart_correction_parameters").fetchone() == (
        2,
        -2.0,
    )
    errors = errors_by_correction(connection)
    assert errors["raw"] == -5.0 and errors["additive"] == -3.0  # only the 2024 bias is removed


def test_training_hours_are_not_in_the_scored_rows(connection):
    add_pairs(connection, TRAIN, [(10, 12), (20, 22)])
    add_pairs(connection, TEST, [(10, 12)])
    build_corrections(connection)
    first = connection.execute("select min(valid_at) from fct_corrected_errors").fetchone()[0]
    assert first >= TEST


def test_linear_correction_fixes_errors_that_grow_with_the_forecast(connection):
    # The summit gets twice the forecast wind plus 1. Additive can't fix that; linear can.
    add_pairs(connection, TRAIN, [(f, 2 * f + 1) for f in (5, 10, 20, 40)])
    add_pairs(connection, TEST, [(f, 2 * f + 1) for f in (8, 30)])
    build_corrections(connection)
    errors = dict(
        connection.execute(
            "select correction, max(abs(error)) from fct_corrected_errors group by correction"
        ).fetchall()
    )
    assert errors["linear"] == pytest.approx(0, abs=1e-9) and errors["additive"] > 1


def test_corrected_wind_is_never_negative(connection):
    add_pairs(connection, TRAIN, [(30, 10), (40, 20)])  # 20 too high, so additive subtracts 20
    add_pairs(connection, TEST, [(5, 3)])
    build_corrections(connection)
    value = connection.execute("select corrected_value from fct_corrected_errors where correction = 'additive'")
    assert value.fetchone()[0] == 0


def test_temperature_is_not_floored(connection):
    add_pairs(connection, TRAIN, [(5, -5), (6, -4)], variable="temperature")
    add_pairs(connection, TEST, [(0, -12)], variable="temperature")
    build_corrections(connection)
    value = connection.execute("select corrected_value from fct_corrected_errors where correction = 'additive'")
    assert value.fetchone()[0] == -10


def test_season_boundaries_follow_meteorological_seasons(connection):
    connection.execute((SQL_DIR / "staging" / "macros.sql").read_text())
    cases = {
        "2024-12-01 00:00:00+00": "winter",
        "2024-02-29 23:00:00+00": "winter",
        "2024-03-01 00:00:00+00": "spring",
        "2024-08-31 23:00:00+00": "summer",
        "2024-11-30 23:00:00+00": "autumn",
    }
    for timestamp, season in cases.items():
        assert connection.execute(f"select season_of(timestamptz '{timestamp}')").fetchone()[0] == season


def test_seasonal_correction_removes_a_bias_that_changes_with_the_season(connection):
    # Winter forecasts run 20 km/h low, summer ones 5 km/h high, in 2024 and again in 2025.
    winter_2024, summer_2024 = dt.datetime(2024, 1, 10, tzinfo=dt.UTC), dt.datetime(2024, 7, 10, tzinfo=dt.UTC)
    winter_2025 = dt.datetime(2025, 1, 10, tzinfo=dt.UTC)
    add_pairs(connection, winter_2024, [(f, f + 20) for f in (10, 30, 50, 70)])
    add_pairs(connection, summer_2024, [(f, f - 5) for f in (10, 30, 50, 70)])
    add_pairs(connection, winter_2025, [(f, f + 20) for f in (20, 40)])
    build_corrections(connection)
    errors = errors_by_correction(connection)
    assert errors["seasonal_linear"] == pytest.approx(0, abs=1e-9)
    assert errors["linear"] < -5  # the year-round fit splits the difference and stays too low in winter
