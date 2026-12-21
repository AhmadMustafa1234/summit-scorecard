# SQL walkthrough

Claude wrote the first SQL models at Ahmad's request on 2026-12-21. This guide is how Ahmad makes them his own: read each model with the guide beside it, answer the questions without AI, then check by running queries. If a question stumps you, that file is next for a walkthrough session.

Run the build first: `make build`. Then open the warehouse:

```
uv run python -c "import duckdb; c = duckdb.connect('data/warehouse.duckdb'); c.execute(\"set TimeZone='UTC'\"); print(c.sql('select * from mart_scorecard limit 5'))"
```

## How the pieces fit

```
raw files (data/raw)                staging (one per source)                  marts
------------------------------      ---------------------------------------   ------------------------------
iem_asos/*.csv.gz              -->  stg_observations                    --+
open_meteo/*.json.gz           -->  stg_forecasts_open_meteo            --+-> fct_forecasts --+
open_meteo_previous_runs/*.gz  -->  stg_forecasts_open_meteo_previous_runs+                   +-> fct_forecast_observation_pairs -> mart_scorecard
nws/*.json.gz                  -->  stg_forecasts_nws                   --+                   |
reference/locations.csv        -->  stg_locations  -----------------------------------------+
```

Staging does the source-specific work: reshape to long format, convert units, put times in UTC. Marts do the shared work: combine, join, measure. `pipeline/build_warehouse.py` runs them in that order, then the data tests in `sql/tests/`.

## Reading order and questions

### 1. `stg_observations.sql`
New ideas: `union all` to turn columns into rows (wide → long), `qualify` with `row_number()` to keep one row per group.
- Why does a report at 05:53 become 06:00 and not 05:00? What line does that?
- Two reports land on the same hour. Which one is kept, and what in the `order by` decides it?
- What happens to a missing value ("M")? To a trace of precipitation ("T")?
- 10 knots is how many km/h? Find the conversion.
- Exercise: write a query that counts, per month, how many hours have a temperature observation. (Hint: `date_trunc('month', observed_hour)`, `count(*)`, `group by`.) Compare with the monthly table in `docs/DATA_SOURCES.md`.

### 2. `stg_forecasts_nws.sql`
New ideas: a CTE made from `values`, joining every file to every variable name (a cross join), `unnest(range(n))` to make n rows.
- What does `"2026-12-20T19:00:00+00:00/PT5H"` mean, and how many rows does it become?
- Why is expanding intervals fine for temperature but only approximate for precipitation probability?
- Where does `issued_at` come from, and why not the time we fetched the file?

### 3. `stg_forecasts_open_meteo.sql` and `..._previous_runs.sql`
New ideas: `json_each` (one row per key of a JSON object), unnesting two lists side by side.
- Why are series names parsed *before* the unnest? (This change made the build about 40 times faster.)
- Why does the daily-pull model need a regex to find the model name, while the backfill gets it from the folder name?
- What does `_previous_day3` mean in words?

### 4. `fct_forecasts.sql`
New ideas: `union all` across sources with matching columns.
- Why drop rows with negative `lead_hours`?
- `lead_days` means slightly different things for `daily_pull` and `previous_runs`. What's the difference, and why does that justify the `dataset` column?

### 5. `fct_forecast_observation_pairs.sql`
New ideas: a three-table inner join.
- Why join through `stg_locations` and not straight from forecasts to observations?
- Which rows disappear in an inner join? (Think: Baker forecasts, gust forecasts in calm hours.)
- Sign check: the forecast says -5 °C, the observation says -3 °C. What's the error, and does "positive bias" mean too warm or too cold?

### 5b. `intermediate/int_observations_checked.sql`
New ideas: `lag` and `lead` to look at neighbouring rows, a named `window`, and the "gaps and islands" trick (`observed_hour - row_number()` is constant across a run of identical values).
- Why does a spike need to jump away from *both* neighbours? What real weather would a one-sided rule wrongly flag?
- The first version flagged 4,498 temperature hours as stuck. Why was 6 hours the wrong limit for temperature at KMWN? (Look at what fraction of readings are whole degrees.)
- Exercise: write a query that lists the 5 longest runs of identical wind speed at MWN, with start time and length. Hint: reuse the `run_id` idea.

### 6. `mart_scorecard.sql`
New ideas: aggregation with `count(distinct ...)`, `avg`, `sqrt`.
- What's the difference between `bias` and `mae`? Can bias be 0 while MAE is large?
- Why is `n_days` a more honest sample size than `n_pairs`?
- Exercise: for Mount Washington wind at lead day 3, which model has the lowest MAE? Write the query yourself.

### 6b. `fct_matched_errors.sql`, `mart_matched_scores.sql`, `mart_matched_differences.sql`
New ideas: `having` to keep only hours every candidate covers, `semi join`, a self-join to pair candidates, window functions (`rank`, `dense_rank`, `min() over`), and a bootstrap written in SQL.
- Why can't you compare two models' MAEs straight from `mart_scorecard`? (Hint: ECMWF's backfill starts 2024-02-04.)
- The bootstrap resamples whole weeks. What would go wrong with resampling single hours? Would the interval get wider or narrower, and why is that dishonest?
- Why `hash(group, replicate, draw) % n_weeks` and not `random()`?
- Exercise: `tests/test_matched_comparison.py::test_interval_comes_from_resampling_weeks_not_hours` expects `ci_low` to be exactly 0. Explain why before you run it.

### 6c. `mart_correction_parameters.sql` and `fct_corrected_errors.sql`
New ideas: `regr_slope` and `regr_intercept` (least squares in SQL), a train/test split by date, `cross join (values ...)` to make one row per method.
- Why must the parameters come from 2024 only? What number would you get if you fitted on all years and scored 2025, and why would it be dishonest?
- The linear fit for 10 m wind has slopes of 2-5. What does a slope of 4 say about how the models see summit wind?
- Exercise: `tests/test_bias_correction.py::test_parameters_come_from_2024_only_and_never_see_the_test_period`. Change the training cutoff in the SQL to 2026 on a scratch copy, predict which assertion fails, then run it. (Don't commit.)

### 7. `sql/tests/*.sql`
- Each test returns the bad rows. Why is that easier to work with than returning true or false?
- Break one on purpose: add a duplicate line to a raw observation file in a scratch copy and watch `unique_observation_keys` fail. (Don't commit it.)

## Early findings to sanity-check (Mount Washington, GFS, backfill)

From the first build (about 890 days, 2024-01 to 2026-06). **These are early numbers, not results.**
- 10 m wind is about 48 km/h too low on average at every lead. Gusts are about 70 km/h too low.
- Temperature is about 2 °C too cold on average. MAE grows from about 1.9 °C at day 1 to 4.5 °C at day 7.
- MAE jumps between day 1 and day 2. A possible reason: Open-Meteo's `gfs_seamless` blends a high-resolution North American model (RRFS, formerly HRRR) into GFS at short leads. **Unverified.** Open-Meteo doesn't say where the cutover is, and RRFS runs out to 84 hours, which doesn't neatly fit a jump at 24 to 48 hours.
