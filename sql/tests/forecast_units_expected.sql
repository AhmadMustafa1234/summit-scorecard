-- Every forecast value arrives in the unit staging assumes. A source that
-- quietly switches units (say °F or mph) fails here instead of skewing errors.
with units as (
    select
        'open_meteo daily_pull' as dataset,
        variable,
        unit
    from stg_forecasts_open_meteo
    union all
    select
        'open_meteo previous_runs' as dataset,
        variable,
        unit
    from stg_forecasts_open_meteo_previous_runs
    union all
    select
        'open_meteo historical' as dataset,
        variable,
        unit
    from stg_forecasts_open_meteo_historical
    union all
    select
        'nws daily_pull' as dataset,
        variable,
        unit
    from stg_forecasts_nws
),

expected (variable, unit) as (
    values
        ('temperature', '°C'),
        ('temperature', 'wmoUnit:degC'),
        ('wind_speed', 'km/h'),
        ('wind_speed', 'wmoUnit:km_h-1'),
        ('wind_gust', 'km/h'),
        ('wind_gust', 'wmoUnit:km_h-1'),
        ('precipitation', 'mm'),
        ('precipitation_probability', 'wmoUnit:percent'),
        ('geopotential_height', 'm')
)

select distinct
    units.dataset,
    units.variable,
    units.unit
from units
anti join expected on units.variable = expected.variable and units.unit = expected.unit
