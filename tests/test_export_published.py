"""Tests for the summary export: it must never publish anything close to raw data."""

import csv

import duckdb
import pytest

from pipeline import export_published as ep


@pytest.fixture
def connection():
    connection = duckdb.connect(":memory:")
    connection.execute("""
        create table mart_matched_scores (
            comparison varchar, location varchar, variable varchar, lead_days integer, held_fixed varchar,
            candidate varchar, n_hours bigint, n_days bigint, first_day date, last_day date,
            bias double, mae double
        )
    """)
    connection.execute("""
        create table mart_observation_quality (
            station varchar, variable varchar, flag varchar, n_hours bigint, first_day date, last_day date
        )
    """)
    return connection


def fill(connection, n_hours):
    for comparison, held, candidate in [("levels", "gfs_seamless", "700hPa"), ("models", "surface", "gfs_seamless")]:
        connection.execute(
            "insert into mart_matched_scores values (?, 'camp_muir', 'temperature', 1, ?, ?, ?, 50, "
            "'2026-01-01', '2026-11-30', 0.1, 1.5)",
            [comparison, held, candidate, n_hours],
        )
    connection.execute(
        "insert into mart_observation_quality values ('MU101', 'wind_speed', 'ok', ?, '2026-01-01', '2026-11-30')",
        [n_hours],
    )


def test_writes_only_the_fixed_summary_columns(connection, tmp_path):
    fill(connection, 5000)
    ep.export(connection, tmp_path)
    with (tmp_path / "camp_muir_leads.csv").open() as file:
        header = next(csv.reader(file))
    assert header == ["model", "variable", "lead_days", "n_hours", "n_days", "first_day", "last_day", "bias", "mae"]


def test_refuses_rows_that_summarise_too_few_hours(connection, tmp_path):
    fill(connection, ep.MIN_HOURS - 1)
    with pytest.raises(ValueError, match="fewer than"):
        ep.export(connection, tmp_path)
    assert list(tmp_path.iterdir()) == []  # nothing written at all


def test_refuses_to_write_empty_files(connection, tmp_path):
    with pytest.raises(ValueError, match="no rows"):
        ep.export(connection, tmp_path)
