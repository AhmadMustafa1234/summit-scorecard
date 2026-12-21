# Status

_Last updated: 2026-12-21 (session 1, continued)_

## Current phase

Phase 0: feasibility spike and setup. Data gate deadline: **2027-01-31**.

## Done (verified)

- Repo created with the docs skeleton, `make probe` and `scripts/phase0_probe.sh`.
- Called Open-Meteo Previous Runs, the NWS gridpoint API, NWS station metadata and the IEM ASOS archive for Mount Washington. Raw responses are in `data/raw/phase0/`. Findings are in `docs/DATA_SOURCES.md`.
- Confirmed that KMWN hourly observations can be downloaded from IEM, at least for recent days.
- `uv` and `gh` installed with Homebrew. Bare uv project pinned to Python 3.12 (`uv run python --version` → 3.12.16).
- NWS User-Agent now reads its contact from the `NWS_CONTACT` env var. The script refuses to run without it.
- Private GitHub repo created: github.com/AhmadMustafa1234/summit-scorecard (branch `master`).
- Daily collector `pipeline/collect_forecasts.py`, for NWS and Open-Meteo at Washington, Baker and Rainier. 9 tests pass. A live run on 2026-12-21 saved all 6 files (76 KB) to a scratch folder, not the repo.
- Workflows: `collect.yml` (daily at 12:15 UTC, plus a manual trigger) and `tests.yml` (on push). `NWS_CONTACT` secret set.
- First collection on GitHub: manual run on 2026-12-21 around 03:25 UTC saved all 6 files and committed them. Day 1 of 7 for the Phase 1 bar. The fetch is off-schedule (03:25, not 12:15 UTC), which the files record.

## Early evidence (8 hours of data, not a finding yet)

On 2026-12-17..18, at six-hour steps (8 hours):
- Observed KMWN wind was 19 to 74 kt.
- Open-Meteo 10 m wind (GFS, ECMWF) was 0.2 to 19 kt.
- GFS 800 hPa wind was 9.5 to 51 kt, much closer to observed.
- GFS 800 hPa temperature was 1.3 to 9.5 °C warmer than observed.

If this pattern holds over a real sample, the 10 m surface variables are the wrong comparison for summit wind and pressure-level variables matter. That raises the stakes of the next item.

## Gate risk found this session

Open-Meteo Previous Runs **rejects pressure-level variables with lead offsets** (HTTP 400). Free-air forecasts at fixed lead times can't be backfilled from this API. They only exist if we collect them daily from now on.

## In progress

Nothing half-done.

## Next 3 tasks

1. Confirm the first *scheduled* run (2026-12-22 12:15 UTC) succeeds, then watch for 7 straight unattended days with no duplicates (the Phase 1 done bar).
2. Observation ingestion: daily KMWN pull from IEM, in the same raw-file style.
3. Check IEM KMWN history depth, Open-Meteo's exact backfill start date and its terms and rate limits, and which pressure levels each model provides.

Also in Phase 0, still to do: draft the NWAC and Mount Washington Observatory emails, start Cascades station research for the data gate, install the quality tooling (ruff, sqlfluff, pytest, pre-commit), the job-posting stack check (Ahmad), and a public deploy by week 3.

## Open questions for Ahmad

- Exercise still open: the primary key for a staging table built from the NWS gridpoint `temperature.values`.

## 5 hrs/week mode (from 2027-03-26 if needed)

To define once collectors exist: keep collectors healthy, fix failures, one small improvement a week.
