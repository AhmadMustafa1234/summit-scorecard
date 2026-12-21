# Status

_Last updated: 2026-12-21, evening session (Ahmad away ~2 h)_

## Current phase

Phase 0 (feasibility) is mostly done. Phase 1 (collectors) is running, and the first Phase 2 pieces (warehouse, scorecard) exist. Data gate deadline: **2027-01-31**.

## Read this first (Ahmad, evening of 2026-12-21)

Everything below is pushed and live at https://ahmadmustafa1234.github.io/summit-scorecard/ unless marked.
1. **Synoptic Open Access approved and used.** A full year (2025-12-22 to 2026-12-20) for Camp Muir, Sunrise Upper, Paradise Wind and Pan Dome is on your Mac only (git-ignored). **Data gate (1) is met.**
2. **Camp Muir verified** at the station's own position. 700 hPa temperature is within about 1.5 °C with almost no bias, while 2 m temperature runs 3-4 °C cold. The anemometer reads a frozen zero in 37% of hours; those hours (and their gusts) are flagged and left out, and the page says this may flatter the wind scores. Only year-long summaries are published (`data/published/`, at least 100 hours per row, enforced), with Synoptic's credit line.
3. **Corrected 7-day outlook** for Mount Washington on the page, refreshed after every daily collection.
4. **"One storm, hour by hour":** 17-18 Feb 2025, summit average 154 km/h; GFS a day ahead said 44, corrected 109.
5. **Quality flags extended:** gusts are flagged when the same hour's wind speed is; known gaps added for MU101 and SUN69.
6. **Six more models** (JMA, ICON, CMA, UKMO, NOAA NBM, ECMWF's AI model) backfilled for Mount Washington and scored in a separate `models_extended` comparison. **Page section ready but published only once the download finished** (see the last commit).
7. A bug caught and fixed: page queries didn't filter by location, so Camp Muir numbers leaked into Mount Washington sentences in local builds (never in the published page).

Nothing cost money; no new tools were installed; no Synoptic raw data is in git (checked before every commit).

## Latest (2026-12-21, afternoon session)

1. **Synoptic:** trial verified. It serves NWAC's Camp Muir, Sunrise, Paradise Wind and Pan Dome. A collector is built and tested but **not scheduled**: the terms forbid redistributing raw data, and you asked why collect what we can't use (DECISIONS). Raw files are git-ignored.
2. **Matched-hours comparison built** (`fct_matched_errors`, `mart_matched_scores`, `mart_matched_differences`): models and levels scored on identical hours, with 95% week-block bootstrap intervals. Validated: rebuilds are identical, and one interval was recomputed independently in Python and matched. Results below.
3. **Bias correction built** (`mart_correction_parameters`, `fct_corrected_errors`): trained on 2024, scored on 2025-26 through the same matched comparison. Results below.
4. Tests: 52 pass. Build about 11 s.

### Matched-hours results (Mount Washington, 2024-01 to 2026-11, about 147-153 weeks per comparison)

Only differences whose 95% interval clearly excludes zero are listed as findings.

**Which model, by lead (10 m wind and 2 m temperature, previous-runs backfill):**
- **Lead 1 day: GFS is clearly best** for both. Temperature MAE 1.86 °C vs GEM 2.51 and ECMWF 2.75. Wind 36.2 km/h vs 44.3 and 46.8.
- **Leads 2-7: GFS drops from best to worst for temperature** (by 0.3-0.6 °C). ECMWF and GEM are statistically tied at leads 3-6, and ECMWF is ahead at lead 7 (by 0.15 °C, interval -0.27 to -0.03, borderline).
- **Leads 2-7 wind: ECMWF best**, about 0.9 km/h better than GFS and about 4 km/h better than GEM. These gaps are real but tiny next to the 35-50 km/h low bias every model has at 10 m.
- The GFS lead-1 advantage and its jump at lead 2 are consistent with a high-resolution model blended into `gfs_seamless` at short range. **Unverified**: check Open-Meteo's seamless documentation.

**Which level, within each model (historical record, about lead 0):**
- **Wind: free-air beats 10 m by 19-29 km/h in every model** (intervals all far from 0). That's the strongest result so far.
- GFS: 800 hPa best (18.0), narrowly ahead of 700 hPa (by 0.6, interval 0.08 to 1.2, borderline). GEM: 700 and 800 hPa tied at 16.05 (different series, checked). ECMWF: 700 hPa (18.0) beats 850 hPa (19.9). ECMWF has no 800 hPa.
- Temperature: surface is best for GFS (1.73 °C) and ECMWF (2.78). For GEM, 800 hPa (1.95) beats surface (2.46).

### Bias correction (trained on 2024, scored on 2025-01 to 2026-11, out of sample)

- **A simple linear correction more than halves 10 m wind error**: MAE 38-53 → 14-25 km/h depending on model and lead. Linear was never worse than additive, and clearly better in 51 of 64 matched comparisons.
- **Corrected free-air wind still beats corrected 10 m wind** in every model, by 3.6-7.7 km/h (lead 0). Best corrected summit wind: GEM 800 hPa 10.2 km/h, ECMWF 850 hPa 11.6, GFS 850 or 800 hPa about 12 (tied).
- **Surprise: after correction, 850 hPa becomes the best level for temperature in all three models** (1.3-1.4 °C) and for wind in ECMWF and GFS, though raw 850 hPa was poor. 850 hPa sits about 450 m below the summit, so its raw values are offset, but its variation tracks the summit best. Why it beats 800 hPa for wind is **unverified**.
- Corrected models by lead: GFS is best for temperature at lead 1. From lead 3, ECMWF is best for temperature by 0.3-0.4 °C. Wind: GEM is best at leads 1-2. From lead 3, ECMWF and GEM are tied and both about 1 km/h better than GFS.
- Correction removes most but not all bias in the test years (wind still 1-5 km/h low), so error characteristics drift a little from year to year.
- What this means for the climb tool: the useful forecast is a corrected free-air (800-850 hPa) wind, which needs lead-specific training data. That's what the daily pressure-level pulls are building. About a year of them is needed before corrected free-air forecasts can be scored by lead.

## Read this first (Ahmad, morning of 2026-12-21)

What happened overnight, in order. Every item is committed and pushed.
1. **Observations:** KMWN hourly reports from the Iowa Environmental Mesonet, backfilled from 2024-01-01 and collected daily (`pipeline/collect_observations.py`).
2. **Open-Meteo backfill:** past forecasts at leads 1-7 days for Mount Washington, 3 models, 2024-01 to 2026-11. Complete: 105 files, committed.
3. **Warehouse:** DuckDB, with SQL staging → marts → `mart_scorecard`, plus 6 SQL data tests (`make build`, about 5 s). **You asked me to write the SQL**, so the brief's ownership rule changed (logged in DECISIONS.md). To make it yours, work through `docs/SQL_WALKTHROUGH.md`.
4. **Quality tooling:** ruff, sqlfluff and pre-commit. CI (`checks.yml`) runs lint and tests on every push.
5. **Anthropic `frontend-design` skill**, installed at project level after reading both files. No plugins installed (reasons in DECISIONS.md).
6. **Cascades data-gate research:** Camp Muir is the only high station, and Baker has none (`docs/DATA_SOURCES.md`).
7. **Data requests** drafted for NWAC and the Mount Washington Observatory (sent by Ahmad on 2026-12-21; drafts kept outside the repo).
8. **Second backfill:** Open-Meteo's "historical forecast" record with 850/800/700 hPa levels. Complete: 105 files, committed. Result: free-air wind halves summit wind error (table below).
9. **Collect workflow hardened:** it rebases and retries the push, and uploads each run's new files as a 30-day artifact.

## Done (verified)

- Repo, docs, `make` commands, private GitHub repo.
- Daily collection on GitHub Actions at 12:15 UTC: NWS and Open-Meteo forecasts for Washington, Baker and Rainier, plus KMWN observations. Manual runs on 2026-12-21 succeeded. **Phase 1 bar: 7 straight unattended days. Day 1 is 2026-12-21. The first scheduled run is 2026-12-22 12:15 UTC.**
- KMWN observations 2024-01-01 to 2026-12-19: 1,084 daily files. 2026-12-20 has no reports in IEM (a real gap). The daily job keeps re-asking for it for 7 days.
- 8 observation gaps longer than 6 h since 2024, listed in `data/reference/known_gaps.csv` as reviewed but with the cause not checked.
- Warehouse traced by hand for one pair (2024-06-15 12:00 UTC, GFS lead 3): the raw IEM row and raw Open-Meteo value match the mart exactly.
- 33 Python tests (collectors, backfill, and SQL logic on small fixtures, including a time zone trap) and 6 SQL data tests, all passing locally and in CI.

## Early evidence (Mount Washington, Open-Meteo backfill 2024-01 to 2026-11, about 1,030-1,050 days per model; not a finding yet)

Mean absolute error (n_days) at lead days 1 / 3 / 5 / 7:

| model | temperature °C | wind speed km/h | gust km/h |
|---|---|---|---|
| GFS (gfs_seamless) | 1.9 / 3.3 / 3.7 / 4.4 | 36 / 48 / 48 / 48 | 41 / 69 / 70 / 72 |
| ECMWF (ecmwf_ifs025) | 2.8 / 3.0 / 3.2 / 3.7 | 47 / 47 / 47 / 47 | no gusts in backfill |
| GEM (gem_seamless) | 2.6 / 3.0 / 3.3 / 3.9 | 44 / 51 / 51 / 51 | 55 / 63 / 65 / 67 |

**Which level represents the summit? (Open-Meteo historical record, about lead 0, 2024-01 to 2026-11, about 1,030-1,065 days, same hours for every level within a model)**

| model | wind MAE: surface / 850 / 800 / 700 hPa (km/h) | temp MAE: surface / 850 / 800 / 700 hPa (°C) |
|---|---|---|
| GFS | 37.5 / 20.9 / **18.0** / 18.6 | **1.7** / 3.6 / 2.3 / 4.0 |
| ECMWF | 46.7 / 19.9 / n/a / **18.0** | **2.8** / 3.5 / n/a / 4.0 |
| GEM | 44.5 / 29.6 / **16.1** / **16.1** | 2.5 / 2.6 / **2.0** / 4.0 |

- **For every model, free-air wind (800 or 700 hPa) has half or less the summit wind error of 10 m wind.** Free-air wind is still biased low by 6-16 km/h.
- The best temperature level depends on the model: surface for GFS and ECMWF, 800 hPa for GEM. Open-Meteo adjusts 2 m temperature to the grid elevation, which helps the surface level.
- So the daily pressure-level pulls (since 2026-12-21) are the only lead-time record for the best wind predictor. This strongly confirms collecting them from day one.

- **Wind error is almost all bias.** Every model's 10 m wind is 35-51 km/h below observed at every lead, and MAE ≈ |bias|. The models aren't so much wrong about the weather as about which air they describe. Next step: does 800 or 700 hPa wind fit better? (historical backfill)
- Temperature is 1-2 °C too cold for every model. ECMWF degrades slowest with lead. GFS is best at day 1.
- GFS and GEM both jump between lead 1 and later leads, and ECMWF doesn't. That fits a high-resolution North American model being blended in at short leads. **Unverified.**
- **Caveat:** each model's numbers here cover slightly different hours. The matched-hours results above replace them for head-to-head comparisons.

## In progress

Nothing half-done. Both backfills finished, and `make build` passes all data tests.

## Public since 2026-12-21

- Repo: https://github.com/AhmadMustafa1234/summit-scorecard (public; old history archived privately).
- Results page: https://ahmadmustafa1234.github.io/summit-scorecard/, rebuilt after each daily collection and only published if all data tests pass.

## Roadmap (Ahmad: "keep building, make it as big as possible", 2026-12-21)

Each layer is finished, tested and published before the next.
1. ~~Data-quality flags~~ (done 2026-12-21: 3 of 51,303 readings flagged, results unchanged).
2. ~~Seasonal scoring~~ (done 2026-12-21: wind is worst in winter everywhere; a seasonal correction helps about 0.5 km/h). Precipitation: **Precipitation is blocked:** KMWN's hourly precipitation is fake zeros (DECISIONS 2026-12-21). Next, check the 6-hour groups in the raw METAR text once IEM is reachable again.
3. More models from Open-Meteo's archive (ICON, UKMO and others, if their history covers 2024): cheap, and makes the scorecard far more complete.
4. NWS scoring, once a few weeks of daily pulls exist. It's the forecast most climbers read.
5. ~~Planner~~ (first version done 2026-12-21: a corrected 7-day outlook for Mount Washington, refreshed daily). Later: free-air wind once a year of daily pressure-level pulls exists, and Camp Muir once it has a training year.
6. ~~First Cascades results~~ (done 2026-12-21: Camp Muir, one year via Synoptic Open Access). **Data gate (1) is met:** hourly near-summit wind and temperature for a Pacific Northwest peak. Gate (2), free-air forecasts at 700-600 hPa, is met for the historical record and live daily collection.

## Next 3 tasks

1. Check the METAR 6-hour precipitation groups once IEM is back; if usable, score precipitation occurrence (roadmap 2). Otherwise move to more models (roadmap 3).
2. Watch the first scheduled runs (2026-12-22 onward) for 7 clean days. Note: on 2026-12-21 ~19:20 UTC the Iowa Environmental Mesonet was unreachable (also from Ahmad's Mac), so the manual collect run failed on observations. The collector re-requests the last 7 days, so this should heal by itself. Check that 2026-12-20/21 KMWN files appear.
3. Ahmad: read the results page and rewrite its text in your own words (`pipeline/build_site.py`, the `render` function). It's a first-person draft. Then the Cascades data gate: wait for replies (follow up about 2027-01-10) and download one Camp Muir season CSV by hand.

Smaller follow-ups: check Open-Meteo's docs on what `gfs_seamless` blends at short leads (explains the lead-1 jump); try a seasonal correction if the linear residuals show a seasonal pattern.

Also still open for Phase 0: the job-posting stack check (Ahmad), deciding whether to move to dbt after that check, and the public deploy target (see questions).

## Open questions for Ahmad

- **Synoptic Open Access approved 2026-12-21** (Washington, 1 year). Backfill of 2025-12-22 onward for MU101, SUN69, PVW54 and MTB50 running locally. Still to decide: durable storage for the raw files (not the public repo) and how daily collection runs. Next build steps: Synoptic staging model, an Open-Meteo backfill for Rainier and Baker over the same year, then the first Camp Muir verification. When they reply, also ask for written OK to publish summary error statistics. Camp Muir wind reads 0.0 for all of 2026-12-14..20, probably an iced sensor.
- **Exercise still open:** the primary key for NWS gridpoint `temperature.values`. Now answered by `stg_forecasts_nws`, so check whether your answer matches the model's key.
- Please change your GitHub password if you haven't. It was typed in chat.

## 5 hrs/week mode (from 2027-03-26 if needed)

- Check the Actions tab once a week. Fix any failed collect run the same week (GitHub emails on failure).
- Run `make build` weekly. If a data test fails, either fix the cause or list the gap in `known_gaps.csv` with a reason.
- One small improvement a week, chosen from "Next 3 tasks".
