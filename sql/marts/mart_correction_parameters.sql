-- Bias-correction parameters learned from the training year only.
-- Grain: one row per (dataset, location, model, level, variable, lead_days).
--
-- Training period: valid_at in 2024. Everything from 2025-01-01 on is the
-- test period, never seen here, so scores on it are out of sample.
--
-- Two corrections, each the simplest of its kind:
--   additive: corrected = forecast - mean_error
--   linear:   corrected = intercept + slope * forecast
--             (least-squares fit of observed on forecast; also fixes
--             errors that grow with the forecast, like wind that is
--             under-forecast more the stronger it blows)
--
-- Only the backfills are used: they have a full training year. Daily pulls
-- can be corrected with these parameters later, matched by model, level,
-- variable and lead day.
create or replace table mart_correction_parameters as
select
    dataset,
    location,
    model,
    level,
    variable,
    lead_days,
    count(*) as n_training_hours,
    avg(error) as mean_error,
    regr_intercept(observed_value, forecast_value) as intercept,
    regr_slope(observed_value, forecast_value) as slope
from fct_forecast_observation_pairs
where
    dataset in ('previous_runs', 'historical')
    and variable in ('temperature', 'wind_speed')
    and valid_at >= timestamptz '2024-01-01 00:00:00+00'
    and valid_at < timestamptz '2025-01-01 00:00:00+00'
group by dataset, location, model, level, variable, lead_days;
