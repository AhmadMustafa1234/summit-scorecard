-- Scores by meteorological season, on the matched hours of each comparison.
-- Grain: one row per (comparison, location, variable, lead_days, held_fixed,
-- candidate, season).
--
-- Season of the valid time (season_of macro: winter = Dec-Feb, and so on).
-- Each season pools every year in the data.
-- Because the hours are matched within a comparison, candidates can be compared
-- within a season; comparing across seasons compares different weather.
create or replace table mart_seasonal_scores as
with seasons as (
    select
        *,
        season_of(valid_at) as season
    from fct_matched_errors
)

select
    comparison,
    location,
    variable,
    lead_days,
    held_fixed,
    candidate,
    season,
    count(*) as n_hours,
    count(distinct cast(valid_at as date)) as n_days,
    round(avg(error), 2) as bias,
    round(avg(abs(error)), 2) as mae
from seasons
group by comparison, location, variable, lead_days, held_fixed, candidate, season;
