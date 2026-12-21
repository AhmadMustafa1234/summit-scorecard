-- Backfilled Open-Meteo "historical forecast" values, long format.
-- Grain: one row per (location, model, level, variable, valid_at).
-- Source: data/raw/open_meteo_historical/<location>/<model>/<YYYY-MM>.json.gz
--
-- Open-Meteo builds this record from the first hours of each model run, so
-- it is roughly a lead-0 forecast. It has no lead times. It is here to
-- compare vertical levels (10 m vs 850/800/700 hPa) against summit
-- observations, not to rank forecasts by lead.
-- Null values (e.g. ECMWF has no 800 hPa level) are dropped.
create or replace table stg_forecasts_open_meteo_historical as
with files as (
    select
        regexp_extract(filename, 'open_meteo_historical/([^/]+)/([^/]+)/[^/]+$', 1) as location,
        regexp_extract(filename, 'open_meteo_historical/([^/]+)/([^/]+)/[^/]+$', 2) as model,
        response
    from read_json(
        'data/raw/open_meteo_historical/*/*/*.json.gz',
        columns = { 'fetched_at_utc': 'TIMESTAMPTZ', 'url': 'VARCHAR', 'response': 'JSON' },
        filename = true
    )
),

-- One row per series. Names are parsed once per series, before the unnest.
series as (
    select
        files.location,
        files.model,
        series.key as series_name,
        open_meteo_level(series.key) as level,
        open_meteo_variable(series.key) as variable,
        files.response -> 'hourly_units' ->> series.key as unit,
        from_json(files.response -> 'hourly' -> 'time', '["VARCHAR"]') as valid_texts,
        from_json(series.value, '["DOUBLE"]') as hourly_values
    from files, json_each(files.response -> 'hourly') as series
    where series.key <> 'time'
),

-- One row per hourly value: the two lists are unnested side by side.
hourly as (
    select
        location,
        model,
        series_name,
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
    level,
    variable,
    timezone('UTC', strptime(valid_text, '%Y-%m-%dT%H:%M')) as valid_at,
    unit,
    value,
    series_name
from hourly
where value is not null;
