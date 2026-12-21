# Status

_Last updated: 2026-12-20 (session 1)_

## Current phase

Phase 0: feasibility spike and setup. Data gate deadline: **2027-01-31**.

## Done (verified)

- Repo created with the docs skeleton, `make probe` and `scripts/phase0_probe.sh`.
- Called Open-Meteo Previous Runs, the NWS gridpoint API, NWS station metadata and the IEM ASOS archive for Mount Washington. Raw responses are in `data/raw/phase0/`. Findings are in `docs/DATA_SOURCES.md`.
- Confirmed that KMWN hourly observations can be downloaded from IEM, at least for recent days.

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

1. Get `uv` installed (needs Ahmad's OK, because it's a global install), set up the Python project, and write a first daily collector that saves the NWS gridpoint JSON and the Open-Meteo pressure-level and surface forecasts as dated raw files. Both are unrecoverable if missed, so this comes before everything else.
2. Decide where collected data lives durably, with size math (raw NWS gridpoint is about 255 KB per pull), and schedule the collector on GitHub Actions.
3. Check IEM KMWN history depth, Open-Meteo's exact backfill start date and its terms and rate limits, and which pressure levels each model provides.

Also in Phase 0, still to do: draft the NWAC and Mount Washington Observatory emails, start Cascades station research for the data gate, install the quality tooling (ruff, sqlfluff, pytest, pre-commit), the job-posting stack check (Ahmad), and a public deploy by week 3.

## Open questions for Ahmad

- OK to install `uv` system-wide (Homebrew or the official installer)? Your Python is 3.14 and the brief says 3.12, which `uv` can manage per project.
- Is there a contact address you want in the NWS User-Agent, for example a project GitHub URL? NWS recommends one. I won't add your email without asking.
- Does this repo go on GitHub now, public or private? GitHub Actions scheduling needs it there.

## 5 hrs/week mode (from 2027-03-26 if needed)

To define once collectors exist: keep collectors healthy, fix failures, one small improvement a week.
