"""Tests for the matched-hours comparison, run on hand-made pairs.

Each test fills fct_forecast_observation_pairs directly, runs only the three
matched-comparison models, and checks one rule: hours are matched across
candidates, groups don't mix, and the bootstrap interval behaves.
"""

import datetime as dt
from pathlib import Path

import pytest

from pipeline.build_warehouse import connect

SQL_DIR = Path(__file__).resolve().parent.parent / "sql"
MATCHED_MODELS = [
    "mart_correction_parameters",
    "fct_corrected_errors",
    "fct_matched_errors",
    "mart_matched_scores",
    "mart_matched_differences",
]
START = dt.datetime(2025, 1, 6, 12, tzinfo=dt.UTC)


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


def add_pair(connection, model, valid_at, error, dataset="previous_runs", level="surface", lead_days=1):
    connection.execute(
        "insert into fct_forecast_observation_pairs values "
        "('open_meteo', ?, 'mount_washington', ?, ?, 'wind_speed', null, ?, ?, 'MWN', null, null, ?)",
        [dataset, model, level, lead_days, valid_at, error],
    )


def build_matched(connection):
    connection.execute((SQL_DIR / "staging" / "macros.sql").read_text())
    for model in MATCHED_MODELS:
        connection.execute((SQL_DIR / "marts" / f"{model}.sql").read_text())


def daily(days):
    return [START + dt.timedelta(days=day) for day in range(days)]


def test_hour_missing_for_one_model_is_dropped_for_all(connection):
    hours = daily(3)
    for hour in hours:
        add_pair(connection, "gfs_seamless", hour, 1.0)
    for hour in hours[:2]:
        add_pair(connection, "ecmwf_ifs025", hour, 2.0)
    build_matched(connection)
    counts = connection.execute(
        "select candidate, n_hours from mart_matched_scores where comparison = 'models' order by candidate"
    ).fetchall()
    assert counts == [("ecmwf_ifs025", 2), ("gfs_seamless", 2)]


def test_consistently_better_model_is_called_better_with_a_tight_interval(connection):
    for hour in daily(28):
        add_pair(connection, "ecmwf_ifs025", hour, -3.0)
        add_pair(connection, "gfs_seamless", hour, 1.0)
    build_matched(connection)
    row = connection.execute(
        "select candidate_a, candidate_b, n_weeks, mae_difference, ci_low, ci_high, better "
        "from mart_matched_differences where comparison = 'models'"
    ).fetchone()
    # Every week has the same difference, so every resample does too.
    assert row == ("ecmwf_ifs025", "gfs_seamless", 4, 2.0, 2.0, 2.0, "gfs_seamless")


def test_equal_models_are_too_close_to_call(connection):
    for day, hour in enumerate(daily(28)):
        add_pair(connection, "ecmwf_ifs025", hour, 1.0 if day % 2 else 3.0)
        add_pair(connection, "gfs_seamless", hour, 3.0 if day % 2 else 1.0)
    build_matched(connection)
    low, high, better = connection.execute(
        "select ci_low, ci_high, better from mart_matched_differences where comparison = 'models'"
    ).fetchone()
    assert low <= 0 <= high and better is None


def test_interval_comes_from_resampling_weeks_not_hours(connection):
    # Week 1: ecmwf much worse. Weeks 2-4: equal. With weeks as the unit, a
    # resample can draw week 1 zero times, so the interval must reach 0.
    for day, hour in enumerate(daily(28)):
        add_pair(connection, "ecmwf_ifs025", hour, 9.0 if day < 7 else 1.0)
        add_pair(connection, "gfs_seamless", hour, 1.0)
    build_matched(connection)
    n_weeks, low, high = connection.execute(
        "select n_weeks, ci_low, ci_high from mart_matched_differences where comparison = 'models'"
    ).fetchone()
    assert n_weeks == 4 and low == 0.0 and high > 2.0


def test_levels_are_compared_within_one_model_only(connection):
    for hour in daily(3):
        for model, offset in [("gfs_seamless", 0.0), ("ecmwf_ifs025", 10.0)]:
            add_pair(connection, model, hour, 1.0 + offset, dataset="historical", level="surface", lead_days=0)
            add_pair(connection, model, hour, 2.0 + offset, dataset="historical", level="700hPa", lead_days=0)
    build_matched(connection)
    rows = connection.execute(
        "select held_fixed, candidate_a, candidate_b, mae_a, mae_b from mart_matched_differences "
        "where comparison = 'levels' order by held_fixed"
    ).fetchall()
    assert rows == [("ecmwf_ifs025", "700hPa", "surface", 12.0, 11.0), ("gfs_seamless", "700hPa", "surface", 2.0, 1.0)]


def test_bootstrap_gives_the_same_numbers_every_build(connection):
    for day, hour in enumerate(daily(35)):
        add_pair(connection, "ecmwf_ifs025", hour, float(day % 5))
        add_pair(connection, "gfs_seamless", hour, float(day % 3))
    build_matched(connection)
    first = connection.execute(
        "select ci_low, ci_high from mart_matched_differences where comparison = 'models'"
    ).fetchall()
    build_matched(connection)
    assert (
        connection.execute(
            "select ci_low, ci_high from mart_matched_differences where comparison = 'models'"
        ).fetchall()
        == first
    )


def test_extra_models_go_to_the_extended_comparison_only(connection):
    for hour in daily(14):
        add_pair(connection, "gfs_seamless", hour, 1.0)
        add_pair(connection, "ecmwf_ifs025", hour, 2.0)
        add_pair(connection, "icon_seamless", hour, 3.0)
    build_matched(connection)
    by_comparison = connection.execute(
        "select comparison, list(candidate order by candidate) from mart_matched_scores group by comparison"
    ).fetchall()
    assert dict(by_comparison) == {
        "models": ["ecmwf_ifs025", "gfs_seamless"],
        "models_extended": ["ecmwf_ifs025", "gfs_seamless", "icon_seamless"],
    }
