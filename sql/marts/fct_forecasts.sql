-- Every forecast value from every source in one shape.
-- Grain: one row per (source, dataset, location, model, level, variable,
--        issued_at, lead_days, valid_at). issued_at is NULL for the backfill.
--
-- dataset separates the Open-Meteo backfill ("previous_runs", leads 1-7 days
-- from Open-Meteo's own run times) from our daily pulls ("daily_pull", leads
-- measured from when we fetched or NWS last updated). The two measure lead
-- time differently, so the scorecard keeps them apart.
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
