# Project brief: Summit Scorecard

Ahmad Mustafa's portfolio project, built with Claude Code from December 2026 to June 2027. It ends with a guided glacier climb (Mount Baker is the leading option) in mid-June 2027, which the tool is used to plan.

## The problem

Mountain weather forecasts for summits are often wrong, and climbers have no way to know which forecast to trust for a given peak, variable and lead time. People check Mountain-Forecast, NWS point forecasts, the Mount Washington Observatory Higher Summits Forecast, OpenSnow and several models, then guess. Nobody publishes an ongoing, honest scorecard of how each source has actually performed against real high-elevation observations.

Summit Scorecard answers two questions:
1. **Track record:** at Mount Washington or Mount Baker, for wind at a 3-day lead, which forecast source has been most accurate, and how wrong is it typically?
2. **Today's confidence:** for a planned summit day, how much do the sources disagree, and given their past errors, what's a realistic range for wind and temperature up high?

This is decision support, not a safety guarantee. Every user-facing page says so.

## Scope for version 1

- **Locations:** Mount Washington, NH (hourly summit observations, KMWN). The Cascades: Mount Baker and Mount Rainier, verified against Northwest Avalanche Center (NWAC) stations if access allows. NWAC asks that its portal not be scraped, so access is by request only.
- **Variables:** air temperature, sustained wind, wind gust, precipitation occurrence.
- **Forecasts:** open models through Open-Meteo (including its Previous Runs archive, for a historical backfill), NWS gridpoint forecasts (collected daily, because they can't be backfilled) and free-air pressure-level forecasts near summit height.

## Quality bar

- Every file has a reason to exist. No speculative features or "just in case" helpers.
- Every published number can be traced back to raw data with one documented query.
- Findings are honest: sample sizes, date ranges, excluded data and uncertainty are always shown.
- Tests check real failure cases (duplicates, gaps, unit mix-ups, time zone errors).
- Code is small, readable and boring. If a simpler version works, use it.
- Verified facts, assumptions and unknowns are kept separate. No data source is described as working until it has been called.
- Before a phase is marked done, a review lists anything unused, unexplained, untested or overclaimed, and each item is fixed or deleted.

## Hard constraints

- Public data only. No employer or other proprietary data, code or figures.
- Follow each source's terms of use and rate limits. No scraping a site that asks not to be scraped. Data whose terms forbid redistribution is never committed.
- Budget: $0 to $10 a month.
- Every pipeline step is idempotent: rerunning a day never creates duplicates.
- Everything is reproducible from the README.

## Tooling rules

Anything installed is read first, comes from an established source, is pinned to a version or commit, and is logged in `docs/DECISIONS.md`. No `curl | sh` installers, unreviewed hooks, obfuscated code or tools that send code or data elsewhere. Project-level installs only.

## Phases

- **Phase 0, feasibility:** call every source, pick stations, record elevations, decide go or pivot.
- **Phase 1, collectors:** daily NWS and Open-Meteo collection, observation ingestion, staging models. Done after 7 straight unattended days with no duplicates.
- **Phase 2, verification:** match forecasts to observations by valid time and lead. Compute bias, MAE and RMSE (temperature, wind), and hit rate and Brier score (precipitation), with data-quality flags and uncertainty.
- **Phase 3, public dashboard:** a scorecard page per location and a planner page with an error-adjusted range, at a public URL that works on a phone.
- **Phase 4, validation and write-up:** feedback from climbers, guides and forecasters, the Baker forecast test, a case study, and an optional statistical bias correction evaluated on held-out data.

## Gates

- **Data gate by 2027-01-31:** (1) hourly near-summit or high-ridge wind and temperature observations for at least one Pacific Northwest peak, and (2) free-air pressure-level forecasts (about 700 to 600 hPa) for it. If the gate fails, keep the pipeline and pivot the domain to a Washington dataset with solid ground truth (air quality or SNOTEL snowpack).
- **If sources turn out statistically indistinguishable,** that's still a finding: the product becomes "how uncertain is the summit forecast?".
- **Revenue is out of scope.** Open-Meteo's free tier is non-commercial.

## Baker climb as a dated test

Before the climb, record the tool's forecast and range for summit day in `docs/BAKER_FORECAST_TEST.md`. Afterwards, score it against observations and the actual conditions.

## How each working session runs

1. Read `docs/STATUS.md` and the latest entries in `docs/DECISIONS.md`.
2. Agree the session's goal.
3. Work in small, tested steps with clear commits.
4. End by updating `STATUS.md` with what is verified done and the next 3 tasks.
