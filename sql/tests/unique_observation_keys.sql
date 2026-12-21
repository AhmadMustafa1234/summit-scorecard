-- No two observations for the same station, hour and variable.
select
    station,
    observed_hour,
    variable,
    count(*) as copies
from stg_observations
group by station, observed_hour, variable
having count(*) > 1
