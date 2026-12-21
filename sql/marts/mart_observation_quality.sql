-- How many observations each quality rule removed from scoring.
-- Grain: one row per (station, variable, flag), including flag = 'ok'.
-- Nothing is dropped silently: every reading is counted here.
create or replace table mart_observation_quality as
select
    station,
    variable,
    coalesce(flag, 'ok') as flag,
    count(*) as n_hours,
    cast(min(observed_hour) as date) as first_day,
    cast(max(observed_hour) as date) as last_day
from int_observations_checked
group by station, variable, coalesce(flag, 'ok');
