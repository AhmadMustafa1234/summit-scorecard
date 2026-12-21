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
make probe   # call each data source for Mount Washington, save raw responses to data/raw/phase0/
```

## Data sources

| Source | Used for | Terms | Status |
|---|---|---|---|
| Open-Meteo Previous Runs API | Model forecasts at fixed lead times | Free tier, non-commercial | Surface verified; pressure-level backfill blocked |
| NWS api.weather.gov gridpoints | NWS point forecasts | US government, public domain | Verified |
| Iowa Environmental Mesonet ASOS | KMWN summit observations | To record | Verified (recent data) |

Details and evidence: `docs/DATA_SOURCES.md`.

## Installed tools

- `uv` 0.14.0 (Homebrew): Python version and dependency management. Project pinned to Python 3.12.
- `gh` 2.108.0 (Homebrew): GitHub CLI, used to create the repo and later to manage Actions.

## Docs

- `docs/PROJECT_BRIEF.md`: goals, scope and rules
- `docs/STATUS.md`: where the project is now
- `docs/DECISIONS.md`: decision log
- `docs/DATA_SOURCES.md`: every source, with evidence
- `docs/DATA_DICTIONARY.md`: tables and columns
