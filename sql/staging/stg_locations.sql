-- One row per forecast point (a summit, or a station such as Camp Muir), from
-- the hand-maintained reference file that the Python collectors also read.
-- elevation_m is the height of the point forecasts are requested for.
-- obs_station is NULL where we have no observations; obs_source says which
-- collector fetches them ('iem' or 'synoptic').
create or replace table stg_locations as
select
    location,
    lat,
    lon,
    elevation_m,
    obs_station,
    obs_source,
    obs_station_elevation_m
from read_csv(
    'data/reference/locations.csv',
    header = true,
    columns = {
        'location': 'VARCHAR',
        'lat': 'DOUBLE',
        'lon': 'DOUBLE',
        'elevation_m': 'DOUBLE',
        'obs_station': 'VARCHAR',
        'obs_source': 'VARCHAR',
        'obs_station_elevation_m': 'DOUBLE'
    }
);
