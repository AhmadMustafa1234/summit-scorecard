-- Small helpers shared by the staging models. Run before them.

-- Open-Meteo names a series like "wind_speed_800hPa" or "temperature_2m".
-- These two macros split that into our variable name and vertical level.
-- Anything unrecognised returns NULL, which a data test catches.
create or replace macro open_meteo_variable(api_name) as
    case
        when api_name in ('temperature_2m') or regexp_matches(api_name, '^temperature_\d+hPa$') then 'temperature'
        when api_name in ('wind_speed_10m') or regexp_matches(api_name, '^wind_speed_\d+hPa$') then 'wind_speed'
        when api_name = 'wind_gusts_10m' then 'wind_gust'
        when api_name = 'precipitation' then 'precipitation'
        when regexp_matches(api_name, '^geopotential_height_\d+hPa$') then 'geopotential_height'
    end;

create or replace macro open_meteo_level(api_name) as
    case
        when regexp_matches(api_name, '_\d+hPa$') then regexp_extract(api_name, '(\d+hPa)$', 1)
        when api_name in ('temperature_2m', 'wind_speed_10m', 'wind_gusts_10m', 'precipitation') then 'surface'
    end;

-- Whole days ahead of the issue time: 0-23 h is day 0, 24-47 h is day 1, and so on.
create or replace macro lead_days_from_hours(lead_hours) as
    cast(floor(lead_hours / 24) as integer);
