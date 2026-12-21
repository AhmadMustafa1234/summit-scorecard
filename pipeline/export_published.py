"""Export summary statistics for stations whose raw data can't be published.

Synoptic's terms allow publishing results but not redistributing its raw
observations, and those raw files never enter git. So the results page can't
rebuild Camp Muir numbers in CI. Instead, this script runs locally (where the
raw files are), and writes small CSVs of year-long summary statistics to
data/published/, which are committed and read by build_site.

Safety: every exported row must summarise at least MIN_HOURS hours. The
export refuses to run otherwise, so no row comes close to an individual
observation. Columns are fixed; there are no timestamps finer than a day.

Run (after make build):  uv run python -m pipeline.export_published
"""

import csv
import sys
from pathlib import Path

import duckdb

from pipeline.build_warehouse import DEFAULT_DATABASE

PUBLISHED_DIR = Path("data/published")
MIN_HOURS = 100

EXPORTS = {
    "camp_muir_heights.csv": """
        select held_fixed as model, candidate as level, variable, n_hours, n_days, first_day, last_day, bias, mae
        from mart_matched_scores
        where location = 'camp_muir' and comparison = 'levels'
        order by variable, model, level
    """,
    "camp_muir_leads.csv": """
        select candidate as model, variable, lead_days, n_hours, n_days, first_day, last_day, bias, mae
        from mart_matched_scores
        where location = 'camp_muir' and comparison = 'models'
        order by variable, model, lead_days
    """,
    "camp_muir_quality.csv": """
        select variable, flag, n_hours, first_day, last_day
        from mart_observation_quality
        where station = 'MU101'
        order by variable, flag
    """,
}


def export(connection, out_dir: Path = PUBLISHED_DIR) -> dict[str, int]:
    """Write every export. Returns rows written per file; raises before writing
    anything if a row summarises fewer than MIN_HOURS hours or a table is empty."""
    results = {}
    for name, sql in EXPORTS.items():
        cursor = connection.execute(sql)
        columns = [column[0] for column in cursor.description]
        rows = cursor.fetchall()
        if not rows:
            raise ValueError(f"{name}: no rows (are the Synoptic raw files present?)")
        too_small = [row for row in rows if row[columns.index("n_hours")] < MIN_HOURS]
        if too_small:
            raise ValueError(f"{name}: {len(too_small)} rows summarise fewer than {MIN_HOURS} hours")
        results[name] = (columns, rows)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, (columns, rows) in results.items():
        with (out_dir / name).open("w", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(columns)
            writer.writerows(rows)
    return {name: len(rows) for name, (_, rows) in results.items()}


def main() -> int:
    with duckdb.connect(str(DEFAULT_DATABASE), read_only=True) as connection:
        connection.execute("set TimeZone = 'UTC'")
        try:
            written = export(connection)
        except ValueError as error:
            print(f"not exported: {error}", file=sys.stderr)
            return 1
    for name, count in written.items():
        print(f"wrote  {PUBLISHED_DIR / name}: {count} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
