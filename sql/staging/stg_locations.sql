-- One row per summit, from the hand-maintained reference file that the
-- Python collectors also read. obs_station is NULL where we have no
-- observations yet.
create or replace table stg_locations as
select
    location,
    lat,
    lon,
    summit_elevation_m,
    obs_station,
    obs_station_elevation_m
from read_csv(
    'data/reference/locations.csv',
    header = true,
    columns = {
        'location': 'VARCHAR',
        'lat': 'DOUBLE',
        'lon': 'DOUBLE',
        'summit_elevation_m': 'DOUBLE',
        'obs_station': 'VARCHAR',
        'obs_station_elevation_m': 'DOUBLE'
    }
);
