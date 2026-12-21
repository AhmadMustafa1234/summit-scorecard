# Summit Scorecard

An ongoing, honest scorecard of how mountain weather forecasts perform against real high-elevation observations, for climbers deciding which forecast to trust.

**Decision support only, not a safety guarantee.**

Status: Phase 0 (feasibility). See `docs/STATUS.md`.

## Run it

Needs `bash`, `curl`, `python3` and [uv](https://docs.astral.sh/uv/) (which installs Python 3.12 for the project with `uv sync`).

NWS requires a contact in the User-Agent header. Set yours first:

```
export NWS_CONTACT=you@example.com
make help
make probe     # call each data source for Mount Washington, save raw responses to data/raw/phase0/
make collect   # save today's forecasts for every location to data/raw/<source>/<location>/<date>.json.gz
make test
```

The daily collection runs on GitHub Actions (`.github/workflows/collect.yml`) and needs a repo secret named `NWS_CONTACT`.

## Data sources

| Source | Used for | Terms | Status |
|---|---|---|---|
| Open-Meteo Previous Runs API | Model forecasts at fixed lead times | Free tier, non-commercial | Surface verified; pressure-level backfill blocked |
| Open-Meteo Forecast API | Daily live forecasts incl. pressure levels | Free tier, non-commercial | Verified |
| NWS api.weather.gov gridpoints | NWS point forecasts | US government, public domain | Verified |
| Iowa Environmental Mesonet ASOS | KMWN summit observations | To record | Verified (recent data) |

Details and evidence: `docs/DATA_SOURCES.md`.

## Installed tools

- `uv` 0.14.0 (Homebrew): Python version and dependency management. Project pinned to Python 3.12.
- `gh` 2.108.0 (Homebrew): GitHub CLI, used to create the repo and later to manage Actions.
- Python packages (pinned in `uv.lock`): `httpx` (HTTP client; retries are our own code), `duckdb` (the warehouse), `pytest` (dev).
- Dev tools (pinned in `uv.lock`): `ruff` (Python lint and format), `sqlfluff` (SQL lint, DuckDB dialect), `pre-commit` (runs both before each commit; set up with `uv run pre-commit install`).
- Claude Code skill: Anthropic's `frontend-design` in `.claude/skills/`, Apache 2.0, pinned to commit c82f95b.
- GitHub Actions, pinned by commit: `actions/checkout` v7.0.1 and `astral-sh/setup-uv` v10.4.2.

## Docs

- `docs/PROJECT_BRIEF.md`: goals, scope and rules
- `docs/STATUS.md`: where the project is now
- `docs/DECISIONS.md`: decision log
- `docs/DATA_SOURCES.md`: every source, with evidence
- `docs/DATA_DICTIONARY.md`: tables and columns
