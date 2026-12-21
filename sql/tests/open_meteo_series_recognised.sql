-- Every Open-Meteo series name was parsed into a variable, level and model.
-- A new or renamed series shows up here instead of silently becoming NULL.
select distinct
    'daily_pull' as dataset,
    series_name
from stg_forecasts_open_meteo
where variable is null or level is null or model is null or model = ''
union all
select distinct
    'previous_runs' as dataset,
    series_name
from stg_forecasts_open_meteo_previous_runs
where variable is null or level is null or lead_days is null
union all
select distinct
    'historical' as dataset,
    series_name
from stg_forecasts_open_meteo_historical
where variable is null or level is null
