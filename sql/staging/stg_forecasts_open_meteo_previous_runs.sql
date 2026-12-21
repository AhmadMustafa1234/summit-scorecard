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
        columns = {'fetched_at_utc': 'TIMESTAMPTZ', 'url': 'VARCHAR', 'response': 'JSON'},
        filename = true
    )
),

series as (
    select
        files.location,
        files.model,
        series.key as series_name,
        files.response -> 'hourly_units' ->> series.key as unit,
        unnest(from_json(files.response -> 'hourly' -> 'time', '["VARCHAR"]')) as valid_text,
        unnest(from_json(series.value, '["DOUBLE"]')) as value
    from files, json_each(files.response -> 'hourly') as series
    where series.key <> 'time'
)

select
    location,
    model,
    cast(regexp_extract(series_name, '_previous_day(\d+)$', 1) as integer) as lead_days,
    open_meteo_level(regexp_replace(series_name, '_previous_day\d+$', '')) as level,
    open_meteo_variable(regexp_replace(series_name, '_previous_day\d+$', '')) as variable,
    timezone('UTC', strptime(valid_text, '%Y-%m-%dT%H:%M')) as valid_at,
    unit,
    value,
    series_name
from series
where value is not null;
