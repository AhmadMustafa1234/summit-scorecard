-- Every forecast value from every source in one shape.
-- Grain: one row per (source, dataset, location, model, level, variable,
--        issued_at, lead_days, valid_at). issued_at is NULL for backfills.
--
-- dataset says where a row came from, and the scorecard never mixes them:
--   daily_pull     our daily collection; lead measured from when we fetched
--                  (Open-Meteo) or NWS last updated
--   previous_runs  Open-Meteo backfill, leads 1-7 days from its own run times
--   historical     Open-Meteo backfill from the first hours of each run,
--                  treated as lead 0; for comparing vertical levels
--
-- Values valid before the issue time (negative leads) are dropped: they are
-- hindcasts, not forecasts.
create or replace table fct_forecasts as
select
    'open_meteo' as source,
    'daily_pull' as dataset,
    location,
    model,
    level,
    variable,
    issued_at,
    lead_days_from_hours(lead_hours) as lead_days,
    valid_at,
    value
from stg_forecasts_open_meteo
where lead_hours >= 0

union all

select
    'open_meteo' as source,
    'previous_runs' as dataset,
    location,
    model,
    level,
    variable,
    null as issued_at,
    lead_days,
    valid_at,
    value
from stg_forecasts_open_meteo_previous_runs

union all

select
    'open_meteo' as source,
    'historical' as dataset,
    location,
    model,
    level,
    variable,
    null as issued_at,
    0 as lead_days,
    valid_at,
    value
from stg_forecasts_open_meteo_historical

union all

select
    'nws' as source,
    'daily_pull' as dataset,
    location,
    'nws_gridpoint' as model,
    'surface' as level,
    variable,
    issued_at,
    lead_days_from_hours(lead_hours) as lead_days,
    valid_at,
    value
from stg_forecasts_nws
where lead_hours >= 0;
