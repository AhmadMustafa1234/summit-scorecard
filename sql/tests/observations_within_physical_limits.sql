-- Observations outside what is physically plausible on a northeastern summit.
-- Mount Washington's record gust is 372 km/h (231 mph, 1934), so wind up to
-- 400 km/h is allowed. Temperature limits are well outside its records
-- (about -46 °C to 22 °C).
select
    station,
    observed_hour,
    variable,
    value
from stg_observations
where
    (variable = 'temperature' and value not between -55 and 35)
    or (variable in ('wind_speed', 'wind_gust') and value not between 0 and 400)
    or (variable = 'precipitation' and value not between 0 and 150)
