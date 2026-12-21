-- Observations from the Synoptic Data API (NWAC stations such as Camp Muir),
-- long format. Same columns and rules as stg_observations_iem.
-- Grain: one row per (station, observed_hour, variable).
-- Source: data/raw/synoptic/<station>/<date>.json.gz, one API response per
-- station per UTC day. These files are never committed (Synoptic's terms), so
-- where they're absent, as in CI, build_warehouse creates this table empty.
--
-- Synoptic returns parallel arrays: date_time plus one array per series, such
-- as air_temp_set_1. Only "set_1" series are used. A station without a sensor
-- simply has no array for it (Paradise Wind has no air_temp).
-- Units are converted to the project standard: wind m/s x 3.6 = km/h.
-- unit keeps what Synoptic said, so a data test can catch a change.
create or replace table stg_observations_synoptic as
with files as (
    select response
    from read_json(
        'data/raw/synoptic/*/*.json.gz',
        columns = { fetched_at_utc: 'TIMESTAMPTZ', url: 'VARCHAR', response: 'JSON' }
    )
),

stations as (
    select
        response -> 'UNITS' as units,
        response -> 'STATION' -> 0 ->> 'STID' as station,
        response -> 'STATION' -> 0 -> 'OBSERVATIONS' as observations
    from files
),

series as (
    select
        stations.station,
        cast(stations.observations -> 'date_time' as varchar[]) as time_texts,
        entry.key as series_name,
        stations.units ->> regexp_replace(entry.key, '_set_\d+$', '') as unit,
        cast(entry.value as double[]) as series_values
    from stations, json_each(stations.observations) as entry
    where entry.key in ('air_temp_set_1', 'wind_speed_set_1', 'wind_gust_set_1')
),

long_format as (
    select
        station,
        series_name,
        unit,
        unnest(time_texts) as time_text,
        unnest(series_values) as raw_value
    from series
),

converted as (
    select
        station,
        cast(time_text as timestamptz) as observed_at,
        case series_name
            when 'air_temp_set_1' then 'temperature'
            when 'wind_speed_set_1' then 'wind_speed'
            when 'wind_gust_set_1' then 'wind_gust'
        end as variable,
        unit,
        case when series_name = 'air_temp_set_1' then raw_value else raw_value * 3.6 end as value
    from long_format
    where raw_value is not null
)

select
    station,
    date_trunc('hour', observed_at + interval 30 minute) as observed_hour,
    observed_at,
    variable,
    value,
    unit
from converted
qualify row_number() over (
    partition by station, date_trunc('hour', observed_at + interval 30 minute), variable
    order by abs(epoch(observed_at) - epoch(date_trunc('hour', observed_at + interval 30 minute)))
) = 1;
