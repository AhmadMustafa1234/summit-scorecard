# Decisions

Newest at the bottom. Format: date, decision, alternatives considered, reason.

## 2026-12-20: Use the raw NWS gridpoint product, not `/forecast/hourly`

- Alternatives: the hourly forecast product.
- Reason: the gridpoint product has SI units and numeric values with explicit validity intervals. The hourly product uses °F and text like "15 mph", which we would have to parse. It also includes gusts and precipitation probability as separate series.

## 2026-12-20: Collect pressure-level forecasts daily from the start

- Alternatives: rely on the Open-Meteo backfill only.
- Reason: Previous Runs rejected `temperature_800hPa_previous_day3` (HTTP 400). Early KMWN comparisons suggest 10 m model wind badly underestimates summit wind. If pressure levels turn out to be the useful variables, every day we don't collect them is lost.

## 2026-12-20: Raw API responses saved untouched before any table design

- Alternatives: parse straight into tables.
- Reason: per the brief. Keeping raw files lets us re-derive staging tables if parsing changes, and it is the trace-back point for every dashboard number.

## 2026-12-20: uv bare project, no package yet

- Alternatives: the default `uv init` package layout (`src/` with a placeholder `main`).
- Reason: there's no Python code yet. A placeholder package would be a file with no reason to exist. We'll add structure when the first collector needs it.

## 2026-12-20: NWS contact read from the NWS_CONTACT environment variable

- Alternatives: hardcode the email in the script.
- Reason: keeps a personal email out of a repo that may go public. In GitHub Actions it will come from a repo secret.

## 2026-12-21: Store collected raw files as gzipped JSON committed to the repo

- Alternatives: object storage free tier (Cloudflare R2), MotherDuck free tier, GitHub Actions artifacts.
- Size math, measured 2026-12-21: one day for 3 summits is about 76 KB gzipped (NWS about 27 KB, Open-Meteo about 45 KB). About 365 × 76 KB ≈ 28 MB a year. Gzipped files don't shrink further in git, so the repo grows by roughly that much each year. GitHub's soft limit is 1 GB.
- Reason: free, no keys or accounts, and every raw file is versioned next to the code. Artifacts expire after 90 days, so they're ruled out. Revisit if we add many locations or a second daily pull.

## 2026-12-21: Collect Baker and Rainier forecasts now, before their observations are sorted out

- Alternatives: Mount Washington only until the Cascades data gate passes.
- Reason: forecasts can't be recovered later, and adding a location costs about 25 KB a day. If the gate fails, we delete them.

## 2026-12-21: One daily pull at 12:15 UTC, keyed by UTC date, first pull of the day wins

- Alternatives: several pulls a day; overwrite on rerun.
- Reason: lead times in whole days need one consistent pull a day. 12:15 UTC is after the 06Z model runs are usually published. Skipping existing files makes reruns safe (no duplicates) and means a manual rerun never replaces the scheduled pull.

## 2026-12-21: Tests don't gate the daily collection

- Alternatives: run pytest before collecting in the same workflow.
- Reason: a broken test must not cost a day of unrecoverable data. Tests run in their own workflow on every code push.

## 2026-12-21: Observations saved one file per station per UTC day, backfilled from 2024-01-01

- Alternatives: one file per collection run; monthly files.
- Reason: the file name is the grain, so a missing file is a visible gap. Backfill uses one request per station for the whole missing range, then splits it by day. Only finished UTC days are saved, so a partial day never gets frozen in a file. 2024-01-01 is before the Open-Meteo backfill starts, so every backfilled forecast has observations to compare against.

## 2026-12-21: Claude writes the SQL models (changes the brief's ownership rule)

- Alternatives: Ahmad writes the staging-to-marts SQL with hints, as the brief says.
- Reason: Ahmad asked for it on 2026-12-21. To keep the brief's goal (he can defend every line), the SQL is plain and commented, and `docs/SQL_WALKTHROUGH.md` has questions to check his understanding. The "if I can't explain a file, we stop" rule still applies.

## 2026-12-21: Plain SQL files run by a small Python runner, laid out like dbt

- Alternatives: dbt-duckdb.
- Reason: fewer concepts to learn first (no Jinja, profiles or ref()). Files follow dbt conventions (staging/, marts/, one model per file, tests as queries that return bad rows), so moving to dbt later is mechanical. Revisit after the Washington job-posting check. If dbt shows up often, migrating is a good learning exercise.

## 2026-12-21: Long format, standard units, UTC everywhere

- Alternatives: wide tables per source; keep each source's units.
- Reason: one shape (variable, level, value) lets every source join to observations the same way. Units are converted once, in staging (°C, km/h, mm), and a data test fails if a source changes units. Every connection sets TimeZone = 'UTC', because DuckDB otherwise shows and casts times in the laptop's zone, and a test proves it.

## 2026-12-21: Observations rounded to the nearest hour

- Alternatives: truncate to the hour; interpolate between reports.
- Reason: METARs go out at about :50 to :55 and describe the top of the next hour. Rounding is the simplest rule that matches them to hourly forecasts. If two reports round to the same hour, the closer one wins.

## 2026-12-21: Keep backfill and daily pulls apart in the scorecard (`dataset` column)

- Reason: the backfill's lead is "N x 24 h before valid time, from Open-Meteo's run time". Ours is "hours since we fetched". Mixing them would blur both.

## 2026-12-21: Install Anthropic's frontend-design skill at project level

- What: `.claude/skills/frontend-design/` (SKILL.md + LICENSE.txt), copied unchanged.
- Source: github.com/anthropics/skills, `skills/frontend-design`, commit c82f95bc9d46711013adb11f692bcd915f559ce0. License: Apache 2.0.
- Review: two files, plain markdown guidance only. No scripts, hooks, network calls or requests for keys.
- Why: the dashboard (Phase 3) must not look generic. The skill's rules match the brief: plain copy, no decorative chrome, accessibility as a floor.
- Not installed: plugins from the Anthropic marketplaces. Claude Code already has `/code-review` and `/security-review` built in, and plugins install at user level, not in the repo. Revisit if a gap shows up.

## 2026-12-21: Quality tools as pinned dev dependencies, run by local pre-commit hooks

- What: ruff 0.17.8, sqlfluff 4.6.1 (DuckDB dialect), pre-commit 4.7.0, pytest 9.2.0. Versions are pinned in uv.lock. All MIT-licensed and widely used.
- How: `.pre-commit-config.yaml` uses `repo: local` hooks that call `uv run`, so pre-commit downloads no hook code. CI (`checks.yml`) runs the same checks.
- Config choices: ruff rules F, E, W, I, B, UP at 120 characters. sqlfluff excludes RF04 (domain words like `value` and `level` are clearer than workarounds) and CP02 (identifier case must match source JSON such as NWS `validTime`, which an auto-fix had lowercased).

## 2026-12-21: Backfill Open-Meteo's historical forecast record to compare vertical levels

- Alternatives: wait for months of daily pressure-level pulls; skip the level question until Phase 2.
- Reason: early numbers show 10 m model wind about 48 km/h below Mount Washington's observed wind at every lead. The open question is whether free-air levels (800 or 700 hPa) represent the summit better. The historical record answers that now from about 3 years of data, at about lead 0, so it says which level to trust, not how good forecasts are days ahead. It's kept in its own `dataset` so it never mixes with lead-time scores. About 105 requests.

## 2026-12-21: Don't run the Synoptic collector daily until access and publishing rights are settled

- Alternatives: run it daily on Ahmad's Mac; push to a second private GitHub repo; commit to this repo.
- Reason: Synoptic's terms forbid redistributing its data, and this repo may go public, so raw files can't go in git (they're git-ignored). Camp Muir only matters if Synoptic grants Open Access or NWAC answers, and either would include history covering these days anyway. If both say no, publishing Camp Muir results is probably not allowed. The trial ends around 2027-01-04, and Camp Muir's wind sensor reads zero right now. So a daily pull until then adds almost nothing. Ahmad asked "why collect data we then can't use?", and that holds.
- Kept: `pipeline/collect_synoptic.py` with tests, ready to schedule once access is settled, and 2026-12-15..20 for 4 stations on Ahmad's Mac (internal use, for designing the staging model).

## 2026-12-21: Compare candidates on matched hours, with a week-block bootstrap in SQL

- What: `fct_matched_errors`, `mart_matched_scores`, `mart_matched_differences`. Models are compared at each lead (previous-runs backfill), levels within each model (historical record).
- Matched hours: each candidate is scored only on hours every candidate in its group covers, so no model is rewarded or punished for missing a hard stretch.
- Resampling unit: calendar weeks, not hours or days. Forecast errors persist for days (one stuck pattern fools every run for a while), so resampling smaller pieces treats correlated hours as independent and makes intervals too narrow. STATUS had said "day-level"; weeks are the more honest choice. Remaining limit: weeks next to each other are still somewhat correlated.
- Paired: the difference is computed hour by hour on the same hours, so shared weather noise cancels. That is why the intervals are tight.
- In SQL, not Python: the warehouse stays the single place results come from, and no numpy/pandas dependency is added. Draws use `hash()`, so rebuilds give identical numbers. This was checked, and one interval was recomputed independently in plain Python (ECMWF minus GFS wind, lead 3: SQL -1.12 to -0.77, Python -1.12 to -0.76).
- 1,000 resamples; the build went from about 5 s to about 7.5 s.
- Caveat: 72 intervals at 95% means a few borderline calls could be luck. Only results with wide margins should be stated as findings.

## 2026-12-21: Bias correction trained on 2024, tested on 2025-26, compared through the matched-hours machinery

- What: `mart_correction_parameters` (fit), `fct_corrected_errors` (apply), and two new comparisons in `fct_matched_errors` (`corrected_models`, `corrected_levels`).
- Methods: additive (subtract mean error) and linear (observed ≈ a + b × forecast). These are the two simplest forms of model output statistics. Seasonal or multi-predictor corrections can come later if these leave a clear pattern.
- Split by time, not at random: a random split would put neighbouring, correlated hours in both sets and flatter the scores. One training year covers every season once.
- Wind floored at 0 after correction.
- Corrected candidates go into `fct_matched_errors` as `<model or level>/<correction>`, so matched hours and bootstrap intervals come for free with no new comparison code.
- Performance: that took `mart_matched_differences` from 72 to 912 pairs and the build to about 98 s. Rewritten to resample each candidate once and subtract per replicate (identical arithmetic, because candidates in a group share hours). The build is back to about 11 s, and all 72 earlier rows are byte-identical.
- Limit: lead-time comparisons are surface-only (the previous-runs backfill has no pressure levels), so "corrected 850 hPa at lead 3" can't be scored until the daily pressure-level pulls have a training year (from about 2027-12).

## 2026-12-21: Make the repo public; publish a static results page on GitHub Pages

- Public, because the code, tests and decision log are the portfolio. Before going public: the original brief (which named an employer and held personal details) and the sent email drafts were removed from all history, and commit emails were changed from the Mac's hostname address to the GitHub noreply address. The cleaned history was pushed to a fresh public repo, so old commits aren't reachable there. The old repo is kept private and archived as `summit-scorecard-archive`. Backups are outside git in `~/summit-scorecard-private/`.
- Repo settings: default workflow token read-only, secret scanning with push protection on, workflow runs for outside contributors' pull requests need approval.
- Page: one static HTML file from `pipeline/build_site.py`. Inline CSS and SVG, no JavaScript, nothing loaded from other sites, so there are no API keys or calls for anyone to take. A test enforces this. System fonts only, so readers aren't sent to a font host.
- Deploy: `pages.yml` rebuilds the warehouse from raw files and publishes only if every data test passes. It runs after each collect run (pushes made with the workflow token don't trigger other workflows) and on code changes.
- Actions added: GitHub's own `configure-pages` v6.0.0 (45bfe01), `upload-pages-artifact` v5.0.1 (184611a) and `deploy-pages` v5.0.1 (368f825), first-party and pinned by commit.
- Copy is first person in Ahmad's voice, as a draft for him to rewrite.

## 2026-12-21: Flag suspect observations and leave them out of scoring

- What: `int_observations_checked` (new `sql/intermediate/` layer) flags one-hour spikes and stuck sensors. `fct_forecast_observation_pairs` uses only unflagged rows, and `mart_observation_quality` counts every exclusion (the brief: never drop data silently).
- Thresholds came from the data, not guesses. Spike: 8 °C and 50 km/h, catching the clear bad reports (-12, -24, -11 °C; 57, 130, 76 km/h) but not smaller wind lulls that may be real. Stuck: just above the longest run seen in about 3 years at KMWN (wind 5 h → limit 6; temperature 21 h → limit 24).
- A first version used 6 h for temperature and flagged 4,498 hours (18%), because KMWN reports whole degrees and the summit often holds one degree for hours in fog. Caught by looking at the output before shipping.
- Result at KMWN: 3 of 51,303 temperature and wind readings flagged. Headline numbers unchanged. The rules matter more for the Cascades (Camp Muir's wind read 0.0 for at least a week in December 2026).
- Not attempted: icing detection from the observation text (remarks) and checks against neighbouring stations. KMWN shows no sign of a stuck or zeroed wind sensor, so there was nothing to tune them on.

## 2026-12-21: Stop loading KMWN hourly precipitation; add a data test for constant series

- Found while starting precipitation scoring: `p01i` is 0.00 in all 25,655 KMWN reports from 2024 to 2026, at one of the wettest places in the Northeast. The raw IEM files say so, so it isn't our conversion. The summit's METARs have no hourly precipitation group, and the archive fills zero.
- Nothing had been scored on it (`mart_scorecard` already excluded precipitation), but every forecast-observation pair for precipitation was against fake zeros.
- Fix: precipitation is removed from `stg_observations` (raw files untouched). The new data test `constant_observation_series` fails if any station variable sits at one value for 30+ days, so this kind of silent failure can't recur unnoticed.
- Precipitation scoring is blocked until a real source is checked: the 6-hour and 24-hour groups in the raw METAR text. IEM was unreachable on 2026-12-21.

## 2026-12-21: Seasonal scores and a seasonal correction

- `mart_seasonal_scores` breaks matched scores down by meteorological season. Wind is worst in winter for every model at every height as forecast (32 of 32), and for 123 of 128 corrected versions. Temperature isn't uniformly worst in winter (some free-air levels are worst in summer), so the page claim is about wind only.
- The year-round correction left wind 12-15 km/h too low in winter and a few km/h too high in summer, so `seasonal_linear` fits one linear correction per season (still 2024 only, tested on 2025-26). Out of sample it helps modestly: about 0.5 km/h for 10 m wind at leads 1-7 (better in 17 of 21 matched comparisons, never significantly worse), and very little at lead 0. One training year means one winter to learn from. Revisit once 2025 can join the training set.
- `season_of` lives in `macros.sql` (now shared by all models), so the season rule is defined once.
- Cost: `mart_matched_differences` grew to 1,608 pairs and the build to about 38 s. Acceptable for a daily CI job. If it grows further, compare only the useful pairs (same level, or same correction) instead of all.

## 2026-12-21: Synoptic Open Access approved; backfill the year now, store raw files locally for the moment

- The history window rolls (one year back from each request), so the backfill started minutes after approval; every day of delay loses a day.
- Raw files go to `data/raw/synoptic/` on Ahmad's Mac, git-ignored: use is limited to the approved research and raw data must not be redistributed, and the repo is public. This replaces the earlier "hold the collector" decision now that access and purpose are settled.
- Still open: where the raw files live durably (the Mac alone is a single copy) and how daily collection runs unattended. Daily collection on the Mac only needs to catch up within the year window, so a missed week costs nothing.

## 2026-12-21: Camp Muir verified at the station's own position; only summaries published

- Camp Muir is its own forecast point (`camp_muir` in `locations.csv`) at MU101's coordinates and height (3,082 m), so scores measure forecast error, not the 1,300 m gap to Rainier's summit. NWS's grid cell there is at 2,891 m.
- Raw Synoptic files stay on Ahmad's Mac. `pipeline/export_published.py` writes year-long summaries to `data/published/` (at least 100 hours per row, enforced), which the page reads. Synoptic's approval email gives wording for public websites, so publishing results with the credit "Weather observations aggregated by Synoptic Data" is within the approval; raw redistribution is not.
- Camp Muir's anemometer reads 0.0 for 6+ hours in 37% of hours (first year), so those hours are flagged and left out; gusts in those hours too (same sensor). This likely removes stormy, iced hours, so Camp Muir wind scores may flatter the forecasts, and the page says so.
- No bias correction for Camp Muir yet: one year can't both train and test. Revisit at the end of 2027 with two years.
- GEM's pressure-level winds at Camp Muir are almost identical to its 10 m wind (levels at or under its terrain), so its height comparison there is not meaningful.

## 2026-12-21: A corrected 7-day outlook on the results page

- What: `mart_outlook` applies the seasonal linear correction (2024 fit, tested 2025-26) to the latest daily pull, by lead day, with each model's out-of-sample MAE as the "give or take". The page shows daytime (7 am to 7 pm Eastern) averages per day as a chart and a range table.
- Why: it turns the scorecard into a planning tool, which is the brief's Phase 3 planner, using only what was validated. The raw 10 m forecast this week says 9-12 km/h; corrected, it's about 60-70 km/h, which is what makes the project's point.
- Limits stated on the page: ranges are plus or minus the typical error (real conditions often fall outside), gusts run higher, and daily-pull leads count from fetch time while the corrections' leads count from the model run (a few hours' difference).
- Not included: free-air (800 hPa) corrected wind by lead, which needs lead-specific training data from the daily pressure-level pulls (about a year).
- A bug found while building it: page queries didn't filter by location, so Camp Muir rows leaked into Mount Washington sentences in local builds (not in CI, which has no Camp Muir observations). All page queries now filter by location.

## 2026-12-21: "One storm, hour by hour" on the results page

- The windiest day in the test years (2025-26) with a full day of forecasts, plus the day before, is chosen automatically, not hand-picked: currently 17-18 February 2025 (summit averaged 154 km/h, peak 215 km/h). It shows GFS 10 m wind made a day ahead (44 km/h on average) and the same forecast corrected (109 km/h).
- Why: averages hide what a bad day looks like, and the chart shows both points at once: the raw number is badly wrong, and correction closes about half the gap but still undersells extreme days.
- Wording avoids safety advice ("enough to tell you not to go" was cut), in line with the page's disclaimer.

## 2026-12-21: Six more models in the past-forecast scorecard, compared separately

- Probed on 2026-12-21 (Previous Runs API, Mount Washington): JMA from 2024-01-02 (leads 1-7, no gusts), ICON from 2024-01-19 (1-6), CMA from 2024-01-19 (1-4), UKMO from 2024-08-16 (1-6), NOAA NBM from 2024-10-09 (1-7), ECMWF AIFS (AI model) from 2025-02-18 (1-7). Not used: AIGFS and ARPEGE (start 2026), HRRR (1 day ahead only), BOM ACCESS (discontinued).
- Backfill only (`EXTRA_PREVIOUS_RUNS_MODELS`), Mount Washington only; daily collection stays at the three core models. Estimated load about 2,500 weighted calls, inside Open-Meteo's free limits.
- `is_core_model` (macros.sql) keeps the existing comparisons and corrections on GFS, ECMWF and GEM over their full history. The extra models go to a new `models_extended` comparison, matched over the window every model covers (from about 2025-02), so a late-starting model can't shrink the main results.
- Corrections stay core-only: the extra models lack a full 2024 training year.

## 2026-12-21: Extended comparison results and what the page shows

- Download finished (158 months, no failures; some requests hung for minutes on Open-Meteo's side, hence the 90 s timeout).
- NOAA's NBM misses the summit wind by 17-21 km/h with almost no bias (1 and 4 days ahead); every raw model misses by 37-53 km/h. The gap to the runner-up is 20-29 km/h, with intervals far from 0. The NBM is post-processed against observations, so it already does roughly what our correction does. For temperature it ties GFS 1 day ahead and is clearly best 4 days ahead. ECMWF's AI model (AIFS) sits mid-pack.
- The page table shows 1 and 4 days ahead only: beyond 4 days, CMA's archive stops reaching that far after August 2025, so the shared window shrinks to half a year of spring and summer. Bold only where the bootstrap says the best is clearly ahead; asterisk where it isn't.
- Follow-up worth considering (not done): add the NBM to daily collection and the outlook, since it's the best summit wind forecast measured.
