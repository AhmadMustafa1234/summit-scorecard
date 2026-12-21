# Data dictionary

## Raw files (not tables)

`data/raw/<source>/<location>/<YYYY-MM-DD>.json.gz`, written by `pipeline/collect_forecasts.py`.

- Grain: one file per (source, location, UTC collection date). Rerunning the same day skips files that already exist.
- `source`: `nws` (raw gridpoint forecast) or `open_meteo` (forecast API, 3 models).
- `location`: `mount_washington`, `mount_baker` or `mount_rainier`.
- Each file is one JSON object:
  - `fetched_at_utc`: ISO timestamp of the fetch, with a time zone.
  - `url`: the exact URL fetched.
  - `response`: the API response, unchanged.

`data/raw/iem_asos/<station>/<YYYY-MM-DD>.csv.gz`, written by `pipeline/collect_observations.py`.

- Grain: one file per (station, UTC observation date). Only finished days are saved. A day with no reports gets no file (a gap, not an empty file).
- Columns, exactly as IEM returns them: `station`, `valid` (UTC, "YYYY-MM-DD HH:MM"), `tmpf` (°F), `sknt` (knots), `gust` (knots), `p01i` (inches in the past hour). `M` = missing, `T` = trace.

`data/raw/open_meteo_previous_runs/<location>/<model>/<YYYY-MM>.json.gz`, written by `pipeline/backfill_open_meteo.py`.

- Grain: one file per (location, model, finished calendar month). Same wrapper as the daily files. Series are named `<variable>_previous_day<N>`, N = 1..7.

`data/raw/open_meteo_historical/<location>/<model>/<YYYY-MM>.json.gz`, also written by `pipeline/backfill_open_meteo.py`.

- Grain: same as above. Series are plain names (`temperature_2m`, `wind_speed_800hPa`, ...): surface variables plus temperature and wind at 850, 800 and 700 hPa, from the first hours of each model run.

## Reference files (hand-maintained)

- `data/reference/locations.csv`: one row per forecast point (a summit, or a station such as Camp Muir, so forecasts are verified at the station's own position). `location`, `lat`, `lon`, `elevation_m` (height of the forecast point), `obs_station` (blank if none), `obs_source` (`iem` or `synoptic`), `obs_station_elevation_m`. Read by both the Python collectors and SQL.
- `data/reference/known_gaps.csv`: observation gaps over 6 hours that a person has reviewed. `station`, `gap_start`, `gap_end` (UTC, the last report before and the first after), `reason`.

## Warehouse tables (`data/warehouse.duckdb`, rebuilt by `make build`, not committed)

Standard units everywhere: temperature °C, wind km/h, precipitation mm (past hour), precipitation probability %, geopotential height m. All timestamps are UTC (`TIMESTAMPTZ`).

### stg_locations
`data/reference/locations.csv` as a table. Key: `location`.

### stg_observations
Key: (`station`, `observed_hour`, `variable`).

| column | meaning |
|---|---|
| station | IEM station id, e.g. MWN |
| observed_hour | report time rounded to the nearest whole hour |
| observed_at | actual report time |
| variable | temperature, wind_speed, wind_gust (precipitation not loaded; see DATA_SOURCES) |
| value | in standard units |

### stg_forecasts_open_meteo (daily pulls)
Key: (`location`, `model`, `issued_at`, `level`, `variable`, `valid_at`). `issued_at` = when we fetched it. `lead_hours` = valid_at − issued_at. `level` = surface or e.g. 800hPa. Also `unit`, `series_name` (as received).

### stg_forecasts_open_meteo_previous_runs (backfill)
Key: (`location`, `model`, `lead_days`, `level`, `variable`, `valid_at`). No issue time.

### stg_forecasts_open_meteo_historical (backfill, about lead 0)
Key: (`location`, `model`, `level`, `variable`, `valid_at`). No issue time and no lead. Used to compare vertical levels against observations.

### stg_forecasts_nws
Key: (`location`, `issued_at`, `variable`, `valid_at`). `issued_at` = NWS updateTime. Intervals expanded to one row per hour. Variables: temperature, wind_speed, wind_gust, precipitation_probability.

### fct_forecasts
All forecasts in one shape. Key: (`source`, `dataset`, `location`, `model`, `level`, `variable`, `issued_at`, `lead_days`, `valid_at`).
- `source`: open_meteo or nws. `dataset`: daily_pull, previous_runs (backfill at leads 1-7) or historical (backfill at about lead 0, all levels).
- `lead_days`: for daily pulls, floor(lead_hours / 24). For the backfill, N from `previous_dayN`. These differ slightly in meaning, which is why `dataset` is kept.
- Negative leads are dropped.

### fct_forecast_observation_pairs
`fct_forecasts` rows that have an observation at the same location (through `stg_locations.obs_station`), hour and variable. Adds `station`, `forecast_value`, `observed_value`, `error` = forecast − observed.

### stg_observations_iem, stg_observations_synoptic, stg_observations
`stg_observations` is the union of one staging model per source, all with the same key (`station`, `observed_hour`, `variable`) and units. `stg_observations_synoptic` reads `data/raw/synoptic/` (never committed); where those files are absent, as in CI, the build creates it empty. It keeps Synoptic's `unit` per row for the `synoptic_units_expected` data test.

### data/published/ (committed summaries)
Year-long summary statistics for stations whose raw data can't be published, written locally by `pipeline/export_published.py` and read by the results page: `camp_muir_heights.csv`, `camp_muir_leads.csv` (model, variable, lead or level, `n_hours`, `n_days`, `first_day`, `last_day`, `bias`, `mae`) and `camp_muir_quality.csv`. Every row summarises at least 100 hours; the export refuses otherwise.

### int_observations_checked
Key: same as `stg_observations`. Every observation plus `flag`: null if fine, `spike` (a one-hour jump away from both neighbours that snaps back: 8 °C, 50 km/h) or `stuck` (identical value for 24 h temperature, 6 h wind). Gusts are flagged `wind_sensor_spike`/`wind_sensor_stuck` when the same hour's wind speed is flagged (same anemometer). Only rows with `flag` null are scored (`fct_forecast_observation_pairs`).

### mart_observation_quality
Key: (`station`, `variable`, `flag`), with `flag = 'ok'` for clean rows. `n_hours`, `first_day`, `last_day`. Everything left out of scoring is counted here.

### mart_scorecard
Key: (`source`, `dataset`, `model`, `location`, `variable`, `level`, `lead_days`). Temperature and wind only.
- `n_pairs` (hours), `n_days` (distinct UTC days, the more honest sample size), `first_day`, `last_day`.
- `bias` (mean error), `mae`, `rmse`, in standard units, rounded to 0.01.

### mart_correction_parameters
Key: (`dataset`, `location`, `model`, `level`, `variable`, `lead_days`, `season`). Learned from 2024 only (the training year); backfill datasets only. `season` is `all` (year-round fit) or `winter`/`spring`/`summer`/`autumn` (fit on that season's 2024 hours).
- `n_training_hours`, `mean_error` (for the additive correction), `intercept` and `slope` (least-squares fit of observed on forecast, for the linear correction).

### fct_corrected_errors
Key: (`dataset`, `location`, `model`, `level`, `variable`, `lead_days`, `valid_at`, `correction`). Test period only (2025-01-01 on).
- `correction`: `raw`, `additive` (forecast - mean_error), `linear` (intercept + slope × forecast) or `seasonal_linear` (the linear fit for the hour's own season).
- `observed_value`, `corrected_value` (wind floored at 0), `error` = corrected - observed.

### fct_matched_errors
Key: (`comparison`, `location`, `variable`, `lead_days`, `held_fixed`, `candidate`, `valid_at`). Errors kept only for hours that every candidate in the group covers.
- `comparison = 'models'`: `candidate` is a model, `held_fixed` is the level (`surface`). Previous-runs backfill, leads 1-7.
- `comparison = 'levels'`: `candidate` is a level, `held_fixed` is the model. Historical record, lead 0.
- `comparison = 'corrected_models'` / `'corrected_levels'`: the same, after bias correction, test period only. `candidate` is `<model or level>/<correction>`, e.g. `850hPa/linear`.
- `error` is forecast - observed. Temperature and wind speed only; gusts are excluded (ECMWF has none, and METAR gusts exist only in gusty hours).

### mart_matched_scores
Key: (`comparison`, `location`, `variable`, `lead_days`, `held_fixed`, `candidate`).
- `n_hours`, `n_days`, `first_day`, `last_day`, `bias`, `mae`, `rmse` on the matched hours, and `mae_rank` (1 = lowest MAE in the group).

### mart_seasonal_scores
Key: (`comparison`, `location`, `variable`, `lead_days`, `held_fixed`, `candidate`, `season`). `n_hours`, `n_days`, `bias`, `mae` on matched hours, by meteorological season of the valid time (`season_of` macro: winter = Dec-Feb). Compare candidates within a season, not across seasons.

### mart_outlook
Key: (`location`, `model`, `variable`, `valid_at`) for the latest daily pull. Mount Washington only (the location with lead-specific corrections), Open-Meteo GFS/ECMWF/GEM, 10 m wind and 2 m temperature. `raw_value`, `corrected_value` (seasonal linear correction for the hour's season and lead day; lead 0 uses the lead 1 fit; wind floored at 0), `typical_error` (that model's out-of-sample MAE after correction at that lead). The page averages it over 7 am to 7 pm Eastern for each day after the fetch day.

### mart_matched_differences
Key: (`comparison`, `location`, `variable`, `lead_days`, `held_fixed`, `candidate_a`, `candidate_b`), with `candidate_a` < `candidate_b` alphabetically.
- `mae_a`, `mae_b`, `mae_difference` (= a - b; negative means A is better), `n_hours`, `n_weeks`.
- `ci_low`, `ci_high`: 95% week-block bootstrap interval for `mae_difference` (1,000 resamples, deterministic via `hash()`).
- `better`: the lower-MAE candidate when the interval excludes 0; null means too close to call.

## Data tests (`sql/tests/`, run by `make build`)

Each returns the rows breaking a rule. Zero rows = pass.
- `unique_observation_keys`, `unique_forecast_keys`: no duplicates.
- `observations_within_physical_limits`: temperature -55..35 °C, wind 0..400 km/h.
- `constant_observation_series`: a station variable (other than gusts) with one single value across 30+ days. Catches dead sensors and fields an archive fills with a default.
- `forecast_units_expected`: every source's unit is the one staging assumes.
- `open_meteo_series_recognised`: every Open-Meteo series parsed into variable, level and model.
- `unexplained_observation_gaps`: gaps over 6 h not listed in `known_gaps.csv`.
