-- Bias-correction parameters learned from the training year only.
-- Grain: one row per (dataset, location, model, level, variable, lead_days, season).
--
-- Training period: valid_at in 2024. Everything from 2025-01-01 on is the
-- test period, never seen here, so scores on it are out of sample.
--
-- season = 'all' is fitted on the whole year; 'winter', 'spring', 'summer'
-- and 'autumn' are fitted on that season's 2024 hours only (season_of macro).
-- Seasonal fits exist because the year-round correction left wind about
-- 12-15 km/h too low in winter and a few km/h too high in summer.
--
-- Corrections that use these parameters (see fct_corrected_errors):
--   additive:        corrected = forecast - mean_error              (season 'all')
--   linear:          corrected = intercept + slope * forecast       (season 'all')
--   seasonal_linear: the same linear fit, using the forecast's own season
-- The linear fit is least squares of observed on forecast. It also fixes
-- errors that grow with the forecast, like wind that is under-forecast more
-- the stronger it blows.
--
-- Only the backfills and the three core models are used: they have a full
-- training year (the extra models start later in 2024 or in 2025). Daily pulls
-- can be corrected with these parameters later, matched by model, level,
-- variable, lead day and season.
create or replace table mart_correction_parameters as
with training_pairs as (
    select
        *,
        season_of(valid_at) as season
    from fct_forecast_observation_pairs
    where
        dataset in ('previous_runs', 'historical')
        and variable in ('temperature', 'wind_speed')
        and is_core_model(model)
        and valid_at >= timestamptz '2024-01-01 00:00:00+00'
        and valid_at < timestamptz '2025-01-01 00:00:00+00'
),

by_season as (
    select
        *,
        season as fit_season
    from training_pairs

    union all

    select
        *,
        'all' as fit_season
    from training_pairs
)

select
    dataset,
    location,
    model,
    level,
    variable,
    lead_days,
    fit_season as season,
    count(*) as n_training_hours,
    avg(error) as mean_error,
    regr_intercept(observed_value, forecast_value) as intercept,
    regr_slope(observed_value, forecast_value) as slope
from by_season
group by dataset, location, model, level, variable, lead_days, fit_season;
