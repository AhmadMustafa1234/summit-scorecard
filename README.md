# Summit Scorecard

An ongoing, honest scorecard of how mountain weather forecasts perform against real high-elevation observations, for climbers deciding which forecast to trust.

**Decision support only, not a safety guarantee.**

Results page: https://ahmadmustafa1234.github.io/summit-scorecard/ (rebuilt after every daily collection).

Status: collection running daily, verification results for Mount Washington published, Cascades observations pending. See `docs/STATUS.md`.

## How it works

```
GitHub Actions, daily 12:15 UTC          make build (local, about 5 s)
---------------------------------        ------------------------------------------------
pipeline/collect_forecasts.py     -->    data/raw/  -->  sql/staging/  -->  sql/marts/  -->  mart_scorecard
pipeline/collect_observations.py  -->    (gzipped,        (long format,     (forecasts
pipeline/backfill_open_meteo.py   -->     committed)       °C, km/h, UTC)    joined to obs)
  (manual, monthly)                                                          + sql/tests/ data tests
```

- Collectors save API responses untouched, one file per source, location and day (or month for the backfill). Reruns never duplicate.
- `data/warehouse.duckdb` is rebuilt from the raw files every time and is not committed. Every number in it traces back to a raw file.
- Locations and their observation stations live in one file, `data/reference/locations.csv`, read by both Python and SQL.

## Run it

Needs `bash`, `curl`, `python3` and [uv](https://docs.astral.sh/uv/) (which installs Python 3.12 for the project with `uv sync`).

NWS requires a contact in the User-Agent header. Set yours first:

```
export NWS_CONTACT=you@example.com
make help
uv sync                       # install Python 3.12 and dependencies
make collect                  # today's NWS and Open-Meteo forecasts for every location
make observations             # finished days of summit observations from the last 7 days
make backfill                 # past Open-Meteo forecasts (leads 1-7 days), finished months since 2024-01
make build                    # rebuild data/warehouse.duckdb and run the SQL data tests
make site                     # build the results page into site/index.html (after make build)
make test                     # Python tests, including SQL logic on small fixtures
uv run pre-commit install     # lint Python (ruff) and SQL (sqlfluff) before each commit
```

Daily collection runs on GitHub Actions (`.github/workflows/collect.yml`) and needs a repo secret named `NWS_CONTACT`. `checks.yml` runs lint and tests on every code push. `make probe` reruns the Phase 0 source checks.

## Data sources

| Source | Used for | Terms | Status |
|---|---|---|---|
| Open-Meteo Previous Runs API | Model forecasts at fixed lead times | Free tier, non-commercial | Surface verified; pressure-level backfill blocked |
| Open-Meteo Forecast API | Daily live forecasts incl. pressure levels | Free tier, non-commercial | Verified |
| NWS api.weather.gov gridpoints | NWS point forecasts | US government, public domain | Verified |
| Iowa Environmental Mesonet ASOS | KMWN summit observations | Public domain; credit to IEM requested | Verified, 2024-01 onward |

Details and evidence: `docs/DATA_SOURCES.md`. Any page that shows the data must credit "Weather data by Open-Meteo.com" (CC BY 4.0) and the Iowa Environmental Mesonet.

## Installed tools

- `uv` 0.14.0 (Homebrew): Python version and dependency management. Project pinned to Python 3.12.
- `gh` 2.108.0 (Homebrew): GitHub CLI, used to create the repo and later to manage Actions.
- Python packages (pinned in `uv.lock`): `httpx` (HTTP client; retries are our own code), `duckdb` (the warehouse), `pytest` (dev).
- Dev tools (pinned in `uv.lock`): `ruff` (Python lint and format), `sqlfluff` (SQL lint, DuckDB dialect), `pre-commit` (runs both before each commit; set up with `uv run pre-commit install`).
- Claude Code skill: Anthropic's `frontend-design` in `.claude/skills/`, Apache 2.0, pinned to commit c82f95b.
- GitHub Actions, pinned by commit: `actions/checkout` v7.0.1, `astral-sh/setup-uv` v10.4.2, `actions/upload-artifact` v7.0.2, and GitHub's Pages actions `actions/configure-pages` v6.0.0, `actions/upload-pages-artifact` v5.0.1, `actions/deploy-pages` v5.0.1.

## Docs

- `docs/PROJECT_BRIEF.md`: goals, scope and rules
- `docs/STATUS.md`: where the project is now
- `docs/DECISIONS.md`: decision log
- `docs/DATA_SOURCES.md`: every source, with evidence
- `docs/DATA_DICTIONARY.md`: raw files, tables, columns and data tests
- `docs/SQL_WALKTHROUGH.md`: guided reading of the SQL models, with questions
