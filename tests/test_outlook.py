"""Tests for the outlook: corrections applied by season and lead, with a fair error range."""

from pathlib import Path

import pytest

from pipeline.build_warehouse import connect

SQL_DIR = Path(__file__).resolve().parent.parent / "sql"
ISSUED = "2026-12-21 12:00:00+00"


@pytest.fixture
def connection():
    connection = connect(":memory:")
    connection.execute((SQL_DIR / "staging" / "macros.sql").read_text())
    connection.execute("""
        create table fct_forecasts (source varchar, dataset varchar, location varchar, model varchar, level varchar,
            variable varchar, issued_at timestamptz, lead_days integer, valid_at timestamptz, value double)
    """)
    connection.execute("""
        create table mart_correction_parameters (dataset varchar, location varchar, model varchar, level varchar,
            variable varchar, lead_days integer, season varchar, n_training_hours bigint, mean_error double,
            intercept double, slope double)
    """)
    connection.execute("""
        create table mart_matched_scores (comparison varchar, location varchar, variable varchar, lead_days integer,
            held_fixed varchar, candidate varchar, mae double)
    """)
    for lead in (1, 2):
        for season, intercept, slope in (("winter", 20.0, 2.0), ("summer", 5.0, 1.0)):
            connection.execute(
                "insert into mart_correction_parameters values ('previous_runs', 'mount_washington', 'gfs_seamless',"
                " 'surface', 'wind_speed', ?, ?, 100, 0, ?, ?)",
                [lead, season, intercept + lead, slope],
            )
        connection.execute(
            "insert into mart_matched_scores values ('corrected_models', 'mount_washington', 'wind_speed', ?,"
            " 'surface', 'gfs_seamless/seasonal_linear', ?)",
            [lead, 10.0 * lead],
        )
    return connection


def add_forecast(connection, valid_at, lead_days, value, issued=ISSUED):
    connection.execute(
        "insert into fct_forecasts values ('open_meteo', 'daily_pull', 'mount_washington', 'gfs_seamless',"
        " 'surface', 'wind_speed', ?, ?, ?, ?)",
        [issued, lead_days, valid_at, value],
    )


def outlook(connection):
    connection.execute((SQL_DIR / "marts" / "mart_outlook.sql").read_text())
    return connection.execute(
        "select lead_days, raw_value, corrected_value, typical_error from mart_outlook order by valid_at"
    ).fetchall()


def test_winter_correction_by_lead_and_lead_zero_uses_the_lead_one_fit(connection):
    add_forecast(connection, "2026-12-21 18:00:00+00", 0, 10.0)
    add_forecast(connection, "2026-12-23 18:00:00+00", 2, 10.0)
    assert outlook(connection) == [(0, 10.0, 41.0, 10.0), (2, 10.0, 42.0, 20.0)]


def test_only_the_latest_pull_is_used(connection):
    add_forecast(connection, "2026-12-22 18:00:00+00", 1, 99.0, issued="2026-12-20 12:00:00+00")
    add_forecast(connection, "2026-12-22 18:00:00+00", 1, 10.0)
    assert [row[1] for row in outlook(connection)] == [10.0]


def test_corrected_wind_is_never_negative(connection):
    connection.execute("update mart_correction_parameters set intercept = -50")
    add_forecast(connection, "2026-12-22 18:00:00+00", 1, 10.0)
    assert outlook(connection)[0][2] == 0
