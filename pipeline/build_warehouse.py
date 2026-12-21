"""Build the DuckDB warehouse from raw files, then run the data tests.

Runs every SQL model in MODELS order into data/warehouse.duckdb, then runs
every query in sql/tests/. A data test is a query that returns the rows
breaking a rule: zero rows means it passes.

The warehouse is rebuilt from scratch each time, so it never drifts from the
raw files and is not committed to git. Paths in the SQL (data/raw/...) are
relative to the current folder, so run it from the project root.

Run:  uv run python -m pipeline.build_warehouse
"""

import sys
from pathlib import Path

import duckdb

SQL_DIR = Path("sql")
DEFAULT_DATABASE = Path("data/warehouse.duckdb")

# Order matters: each model can only read tables built before it.
MODELS = [
    "staging/macros.sql",
    "staging/stg_locations.sql",
    "staging/stg_observations_iem.sql",
    "staging/stg_observations_synoptic.sql",
    "staging/stg_observations.sql",
    "staging/stg_forecasts_open_meteo.sql",
    "staging/stg_forecasts_open_meteo_previous_runs.sql",
    "staging/stg_forecasts_open_meteo_historical.sql",
    "staging/stg_forecasts_nws.sql",
    "intermediate/int_observations_checked.sql",
    "marts/fct_forecasts.sql",
    "marts/fct_forecast_observation_pairs.sql",
    "marts/mart_scorecard.sql",
    "marts/mart_observation_quality.sql",
    "marts/mart_correction_parameters.sql",
    "marts/fct_corrected_errors.sql",
    "marts/fct_matched_errors.sql",
    "marts/mart_matched_scores.sql",
    "marts/mart_seasonal_scores.sql",
    "marts/mart_outlook.sql",
    "marts/mart_matched_differences.sql",
]


def connect(database: Path | str) -> duckdb.DuckDBPyConnection:
    """Open the database with UTC as the session time zone, so dates and
    hours never shift to the local time of whoever runs the build."""
    connection = duckdb.connect(str(database))
    connection.execute("set TimeZone = 'UTC'")
    return connection


# Sources whose raw files may legitimately be absent: Synoptic data can't be
# committed, so CI and fresh clones have none. Each maps to the glob its model
# reads and the empty table to create instead, with the model's columns.
OPTIONAL_SOURCES = {
    "staging/stg_observations_synoptic.sql": (
        "data/raw/synoptic/*/*.json.gz",
        "create or replace table stg_observations_synoptic (station varchar, observed_hour timestamptz,"
        " observed_at timestamptz, variable varchar, value double, unit varchar)",
    ),
}


def build(connection: duckdb.DuckDBPyConnection, sql_dir: Path = SQL_DIR) -> None:
    for model in MODELS:
        optional = OPTIONAL_SOURCES.get(model)
        if optional and not any(Path().glob(optional[0])):
            print(f"note   no raw files for {model}; building it empty")
            connection.execute(optional[1])
            continue
        connection.execute((sql_dir / model).read_text())


def run_data_tests(connection: duckdb.DuckDBPyConnection, sql_dir: Path = SQL_DIR) -> dict[str, list[tuple]]:
    """Returns {test name: failing rows} for every test that found problems."""
    failures = {}
    for test in sorted((sql_dir / "tests").glob("*.sql")):
        rows = connection.execute(test.read_text()).fetchall()
        if rows:
            failures[test.stem] = rows
    return failures


def main() -> int:
    DEFAULT_DATABASE.unlink(missing_ok=True)
    with connect(DEFAULT_DATABASE) as connection:
        build(connection)
        for table in [
            "stg_observations",
            "fct_forecasts",
            "fct_forecast_observation_pairs",
            "mart_scorecard",
            "fct_matched_errors",
            "mart_matched_differences",
        ]:
            count = connection.execute(f"select count(*) from {table}").fetchone()[0]
            print(f"built  {table}: {count:,} rows")
        failures = run_data_tests(connection)
    for test, rows in failures.items():
        print(f"FAILED data test {test}: {len(rows)} rows, first: {rows[:3]}", file=sys.stderr)
    print("data tests: all passed" if not failures else f"data tests: {len(failures)} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
