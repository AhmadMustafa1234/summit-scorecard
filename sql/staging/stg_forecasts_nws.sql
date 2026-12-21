-- NWS gridpoint forecasts from the daily collector, long format.
-- Grain: one row per (location, issued_at, variable, valid_at).
-- Source: data/raw/nws/<location>/<date>.json.gz
--
-- issued_at is the forecast's updateTime: when forecasters last edited the grid.
--
-- NWS gives each value a validity interval, e.g. "2026-12-20T19:00:00+00:00/PT5H"
-- means the same value holds for 5 hours from 19:00. We expand every interval
-- into one row per hour. That is right for temperature and wind (the value
-- holds for each hour). For precipitation probability it is approximate: the
-- probability is for the whole interval, not for each hour.
create or replace table stg_forecasts_nws as
with files as (
    select
        regexp_extract(filename, 'nws/([^/]+)/[^/]+$', 1) as location,
        response
    from read_json(
        'data/raw/nws/*/*.json.gz',
        columns = { 'fetched_at_utc': 'TIMESTAMPTZ', 'url': 'VARCHAR', 'response': 'JSON' },
        filename = true
    )
),

variable_names (nws_name, variable) as (
    values
        ('temperature', 'temperature'),
        ('windSpeed', 'wind_speed'),
        ('windGust', 'wind_gust'),
        ('probabilityOfPrecipitation', 'precipitation_probability')
),

intervals as (
    select
        files.location,
        cast(files.response -> 'properties' ->> 'updateTime' as timestamptz) as issued_at,
        variable_names.variable,
        files.response -> 'properties' -> variable_names.nws_name ->> 'uom' as unit,
        unnest(from_json(
            files.response -> 'properties' -> variable_names.nws_name -> 'values',
            '[{"validTime": "VARCHAR", "value": "DOUBLE"}]'
        )) as entry
    from files, variable_names
),

parsed as (
    select
        intervals.location,
        intervals.issued_at,
        intervals.variable,
        intervals.unit,
        cast(split_part(entry.validTime, '/', 1) as timestamptz) as interval_start,
        -- ISO 8601 duration such as "PT5H" or "P1DT6H": days x 24 + hours
        coalesce(cast(nullif(regexp_extract(split_part(entry.validTime, '/', 2), '(\d+)D', 1), '') as integer), 0) * 24
        + coalesce(cast(nullif(regexp_extract(split_part(entry.validTime, '/', 2), 'T(\d+)H', 1), '') as integer), 0)
            as interval_hours,
        entry.value
    from intervals
)

select
    location,
    issued_at,
    variable,
    interval_start + to_hours(hour_offset) as valid_at,
    epoch(interval_start + to_hours(hour_offset) - issued_at) / 3600 as lead_hours,
    unit,
    value
from parsed, unnest(range(interval_hours)) as hours (hour_offset)
where value is not null;
