-- How wrong each forecast has been, by source, model, location, variable,
-- level and lead day. This is the table behind the leaderboard.
-- Grain: one row per (source, dataset, model, location, variable, level, lead_days).
--
-- bias = mean error (positive = forecasts too high), mae = mean absolute
-- error, rmse = root mean squared error (punishes big misses more).
-- Units: °C for temperature, km/h for wind.
--
-- n_pairs counts hourly pairs, but hours on the same day are not independent.
-- n_days is the more honest sample size. Confidence intervals come in Phase 2.
--
-- Precipitation is left out: it needs hit rate and Brier score (Phase 2),
-- not mean error.
create or replace table mart_scorecard as
select
    source,
    dataset,
    model,
    location,
    variable,
    level,
    lead_days,
    count(*) as n_pairs,
    count(distinct cast(valid_at as date)) as n_days,
    cast(min(valid_at) as date) as first_day,
    cast(max(valid_at) as date) as last_day,
    round(avg(error), 2) as bias,
    round(avg(abs(error)), 2) as mae,
    round(sqrt(avg(error * error)), 2) as rmse
from fct_forecast_observation_pairs
where variable in ('temperature', 'wind_speed', 'wind_gust')
group by source, dataset, model, location, variable, level, lead_days;
