-- All observations, from every source, in one long table.
-- Grain: one row per (station, observed_hour, variable). Station ids don't
-- overlap between sources (IEM: MWN; Synoptic: MU101 and other NWAC ids).
create or replace table stg_observations as
select
    station,
    observed_hour,
    observed_at,
    variable,
    value
from stg_observations_iem

union all

select
    station,
    observed_hour,
    observed_at,
    variable,
    value
from stg_observations_synoptic;
