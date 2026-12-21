-- Scores for each candidate on the matched hours of its comparison.
-- Grain: one row per (comparison, location, variable, lead_days, held_fixed, candidate).
--
-- Unlike mart_scorecard, every candidate in a group is scored on the same
-- hours, so their MAEs can be compared directly. Whether a gap between two
-- MAEs is bigger than chance is answered by mart_matched_differences.
-- Units: °C for temperature, km/h for wind.
create or replace table mart_matched_scores as
select
    comparison,
    location,
    variable,
    lead_days,
    held_fixed,
    candidate,
    count(*) as n_hours,
    count(distinct cast(valid_at as date)) as n_days,
    cast(min(valid_at) as date) as first_day,
    cast(max(valid_at) as date) as last_day,
    round(avg(error), 2) as bias,
    round(avg(abs(error)), 2) as mae,
    round(sqrt(avg(error * error)), 2) as rmse,
    rank() over (
        partition by comparison, location, variable, lead_days, held_fixed
        order by avg(abs(error))
    ) as mae_rank
from fct_matched_errors
group by comparison, location, variable, lead_days, held_fixed, candidate;
