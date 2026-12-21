-- Live Open-Meteo forecasts from the daily collector, long format.
-- Grain: one row per (location, model, issued_at, level, variable, valid_at).
-- Source: data/raw/open_meteo/<location>/<date>.json.gz
--
-- Open-Meteo doesn't say when its model ran, so issued_at is the time we
-- fetched the forecast. Leads measured from it are a little longer than
-- the true lead from the model run.
--
-- Series are named "<api variable>_<model>", e.g. "wind_speed_800hPa_gfs_seamless".
-- Null values (e.g. ECMWF has no 800 hPa level) are dropped.
create or replace table stg_forecasts_open_meteo as
with files as (
    select
        regexp_extract(filename, 'open_meteo/([^/]+)/[^/]+$', 1) as location,
        fetched_at_utc as issued_at,
        response
    from read_json(
        'data/raw/open_meteo/*/*.json.gz',
        columns = { 'fetched_at_utc': 'TIMESTAMPTZ', 'url': 'VARCHAR', 'response': 'JSON' },
        filename = true
    )
),

-- One row per series, with its name split into api_name and model. Done
-- before the unnest so the regex runs once per series, not once per hour.
series as (
    select
        files.location,
        files.issued_at,
        series.key as series_name,
        regexp_extract(
            series.key, '^(temperature_2m|wind_speed_10m|wind_gusts_10m|precipitation|[a-z_]+_\d+hPa)_', 1
        ) as api_name,
        regexp_extract(
            series.key, '^(temperature_2m|wind_speed_10m|wind_gusts_10m|precipitation|[a-z_]+_\d+hPa)_(.+)$', 2
        ) as model,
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
        issued_at,
        series_name,
        model,
        open_meteo_level(api_name) as level,
        open_meteo_variable(api_name) as variable,
        unit,
        timezone('UTC', strptime(unnest(valid_texts), '%Y-%m-%dT%H:%M')) as valid_at,
        unnest(hourly_values) as value
    from series
)

select
    location,
    model,
    issued_at,
    level,
    variable,
    valid_at,
    epoch(valid_at - issued_at) / 3600 as lead_hours,
    unit,
    value,
    series_name
from hourly
where value is not null;
