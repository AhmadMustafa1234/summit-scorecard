-- A station variable that has held one single value across 30 or more days of
-- reports is almost certainly not being measured: a dead sensor, or a field the
-- station never reports that the archive fills with a default. KMWN's hourly
-- precipitation was 0.00 for three years for exactly that reason.
-- Gusts are exempt: they're only reported in gusty hours, so a quiet month is
-- possible in principle.
select
    station,
    variable,
    cast(min(observed_hour) as date) as first_day,
    cast(max(observed_hour) as date) as last_day,
    min(value) as only_value
from stg_observations
where variable <> 'wind_gust'
group by station, variable
having
    count(distinct value) = 1
    and date_diff('day', min(observed_hour), max(observed_hour)) >= 30
