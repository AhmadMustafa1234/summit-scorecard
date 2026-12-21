# Status

_Last updated: 2026-12-21, early morning UTC (overnight session)_

## Current phase

Phase 0 (feasibility) is mostly done. Phase 1 (collectors) is running, and the first Phase 2 pieces (warehouse, scorecard) exist. Data gate deadline: **2027-01-31**.

## Read this first (Ahmad, morning of 2026-12-21)

What happened overnight, in order. Every item is committed and pushed.
1. **Observations:** KMWN hourly reports from the Iowa Environmental Mesonet, backfilled from 2024-01-01 and collected daily (`pipeline/collect_observations.py`).
2. **Open-Meteo backfill:** past forecasts at leads 1-7 days for Mount Washington, 3 models, 2024-01 to 2026-11. Complete: 105 files, committed.
3. **Warehouse:** DuckDB, with SQL staging → marts → `mart_scorecard`, plus 6 SQL data tests (`make build`, about 5 s). **You asked me to write the SQL**, so the brief's ownership rule changed (logged in DECISIONS.md). To make it yours, work through `docs/SQL_WALKTHROUGH.md`.
4. **Quality tooling:** ruff, sqlfluff and pre-commit. CI (`checks.yml`) runs lint and tests on every push.
5. **Anthropic `frontend-design` skill**, installed at project level after reading both files. No plugins installed (reasons in DECISIONS.md).
6. **Cascades data-gate research:** Camp Muir is the only high station, and Baker has none (`docs/DATA_SOURCES.md`).
7. **Email drafts** for you to send: `docs/drafts/nwac_api_request.md` and `docs/drafts/mwobs_data_request.md`.
8. **Second backfill:** Open-Meteo's "historical forecast" record with 850/800/700 hPa levels, to test which level represents the summit.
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

**Which level represents the summit? (GFS historical record, about lead 0, 1,035 days, same hours for every level)**

| GFS level | wind MAE km/h | wind bias | temp MAE °C | temp bias |
|---|---|---|---|---|
| surface (10 m / 2 m) | 37.2 | -36.8 | **1.7** | -1.2 |
| 850 hPa | 20.8 | -19.7 | 3.6 | +3.5 |
| 800 hPa | **17.9** | -15.7 | 2.2 | +1.6 |
| 700 hPa | 18.5 | -8.3 | 4.0 | -2.8 |

- **800 hPa wind roughly halves the summit wind error compared with 10 m wind.** Surface temperature is best, because Open-Meteo already adjusts 2 m temperature to the grid elevation (1,908 m). So a summit forecast probably needs surface temperature with 800 hPa wind.
- That makes the daily pressure-level pulls (since 2026-12-21) the only lead-time record for the best wind predictor. ECMWF and GEM historical: pending the backfill.

- **Wind error is almost all bias.** Every model's 10 m wind is 35-51 km/h below observed at every lead, and MAE ≈ |bias|. The models aren't so much wrong about the weather as about which air they describe. Next step: does 800 or 700 hPa wind fit better? (historical backfill)
- Temperature is 1-2 °C too cold for every model. ECMWF degrades slowest with lead. GFS is best at day 1.
- GFS and GEM both jump between lead 1 and later leads, and ECMWF doesn't. That fits a high-resolution North American model being blended in at short leads. **Unverified.**
- **Caveat:** each model's numbers cover slightly different hours (ECMWF starts 2024-02-04, gusts are reported only in gusty hours). A fair head-to-head needs matched hours, which is a Phase 2 task.

## In progress

- Backfills running on Ahmad's laptop overnight (not GitHub). If either was cut short, `make backfill` resumes it and skips finished months. Then run `make build`.

## Next 3 tasks

1. Finish both backfills, commit the raw files, and run `make build`. Compare 10 m, 850, 800 and 700 hPa wind error at Mount Washington (historical dataset, lead 0).
2. Watch the first scheduled runs (2026-12-22 onward) for 7 clean days.
3. Ahmad: send the NWAC email and download one Camp Muir season CSV by hand from the NWAC portal, so we can design Cascades observation ingestion.

Also still open for Phase 0: the job-posting stack check (Ahmad), deciding whether to move to dbt after that check, and the public deploy target (see questions).

## Open questions for Ahmad

- **Synoptic Data Open Access** gives free API access with a .edu email, which may include Camp Muir. Do you want to sign up with your Drexel address? It needs you to accept their terms.
- **Public deploy by week 3:** GitHub Pages needs a public repo on the free plan. Options: make the repo public, or host a static site elsewhere for free (Cloudflare Pages, Netlify). Your call. Nothing is published yet.
- **Exercise still open:** the primary key for NWS gridpoint `temperature.values`. Now answered by `stg_forecasts_nws`, so check whether your answer matches the model's key.
- Please change your GitHub password if you haven't. It was typed in chat.

## 5 hrs/week mode (from 2027-03-26 if needed)

- Check the Actions tab once a week. Fix any failed collect run the same week (GitHub emails on failure).
- Run `make build` weekly. If a data test fails, either fix the cause or list the gap in `known_gaps.csv` with a reason.
- One small improvement a week, chosen from "Next 3 tasks".
