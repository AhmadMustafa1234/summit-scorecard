-- Synoptic series whose unit isn't the one staging converts from.
-- Staging asks for metric units: air_temp in Celsius, wind in m/s.
select distinct
    station,
    variable,
    unit
from stg_observations_synoptic
where
    (variable = 'temperature' and unit <> 'Celsius')
    or (variable in ('wind_speed', 'wind_gust') and unit <> 'm/s')
