-- Backfilled Open-Meteo forecasts at fixed lead days, long format.
-- Grain: one row per (location, model, lead_days, level, variable, valid_at).
-- Source: data/raw/open_meteo_previous_runs/<location>/<model>/<YYYY-MM>.json.gz
--
-- Series are named "<api variable>_previous_day<N>": the value the model
-- forecast N x 24 hours before valid_at. There is no issue time, only the lead.
-- Null values (before a model's archive starts) are dropped.
create or replace table stg_forecasts_open_meteo_previous_runs as
with files as (
    select
        regexp_extract(filename, 'open_meteo_previous_runs/([^/]+)/([^/]+)/[^/]+$', 1) as location,
        regexp_extract(filename, 'open_meteo_previous_runs/([^/]+)/([^/]+)/[^/]+$', 2) as model,
        response
    from read_json(
        'data/raw/open_meteo_previous_runs/*/*/*.json.gz',
        columns = { 'fetched_at_utc': 'TIMESTAMPTZ', 'url': 'VARCHAR', 'response': 'JSON' },
        filename = true
    )
),

-- One row per series. Names are parsed here, once per series, because doing
-- it after the unnest would repeat the regex work for every hourly value.
series as (
    select
        files.location,
        files.model,
        series.key as series_name,
        cast(regexp_extract(series.key, '_previous_day(\d+)$', 1) as integer) as lead_days,
        open_meteo_level(regexp_replace(series.key, '_previous_day\d+$', '')) as level,
        open_meteo_variable(regexp_replace(series.key, '_previous_day\d+$', '')) as variable,
        files.response -> 'hourly_units' ->> series.key as unit,
        from_json(files.response -> 'hourly' -> 'time', '["VARCHAR"]') as valid_texts,
        from_json(series.value, '["DOUBLE"]') as hourly_values
    from files, json_each(files.response -> 'hourly') as series
    where series.key <> 'time'
),

-- One row per hourly value: unnest of two equal-length lists in one select
-- pairs them up row by row.
hourly as (
    select
        location,
        model,
        series_name,
        lead_days,
        level,
        variable,
        unit,
        unnest(valid_texts) as valid_text,
        unnest(hourly_values) as value
    from series
)

select
    location,
    model,
    lead_days,
    level,
    variable,
    timezone('UTC', strptime(valid_text, '%Y-%m-%dT%H:%M')) as valid_at,
    unit,
    value,
    series_name
from hourly
where value is not null;
