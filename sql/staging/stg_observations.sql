-- Summit observations, long format.
-- Grain: one row per (station, observed_hour, variable).
-- Source: data/raw/iem_asos/<station>/<date>.csv.gz (routine hourly METARs).
--
-- Units are converted to the project standard: temperature °C, wind km/h,
-- precipitation mm in the past hour.
--
-- METARs go out just before the hour (05:53 describes about 06:00), so each
-- report is assigned to the nearest whole hour to line up with forecasts.
-- If two reports land on the same hour, the one closest to it is kept.
-- Missing values ("M") are dropped. A trace of precipitation ("T") is kept
-- as 0.1 mm so it still counts as precipitation occurring.
create or replace table stg_observations as
with reports as (
    select
        station,
        -- IEM gives UTC because we request tz=Etc/UTC; mark it as UTC explicitly.
        timezone('UTC', strptime(valid, '%Y-%m-%d %H:%M')) as observed_at,
        nullif(tmpf, 'M') as tmpf,
        nullif(sknt, 'M') as sknt,
        nullif(gust, 'M') as gust,
        nullif(p01i, 'M') as p01i
    from read_csv('data/raw/iem_asos/*/*.csv.gz', header = true, all_varchar = true)
),

long_format as (
    select
        station,
        observed_at,
        'temperature' as variable,
        (cast(tmpf as double) - 32) * 5 / 9 as value
    from reports
    union all
    select
        station,
        observed_at,
        'wind_speed' as variable,
        cast(sknt as double) * 1.852 as value
    from reports
    union all
    select
        station,
        observed_at,
        'wind_gust' as variable,
        cast(gust as double) * 1.852 as value
    from reports
    union all
    select
        station,
        observed_at,
        'precipitation' as variable,
        if(p01i = 'T', 0.1, cast(p01i as double) * 25.4) as value
    from reports
)

select
    station,
    date_trunc('hour', observed_at + interval 30 minute) as observed_hour,
    observed_at,
    variable,
    value
from long_format
where value is not null
qualify row_number() over (
    partition by station, date_trunc('hour', observed_at + interval 30 minute), variable
    order by abs(epoch(observed_at) - epoch(date_trunc('hour', observed_at + interval 30 minute))), observed_at
) = 1;
