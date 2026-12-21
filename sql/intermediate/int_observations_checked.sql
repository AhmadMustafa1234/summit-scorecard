-- Every observation with a quality flag. Flagged rows are kept here and
-- counted in mart_observation_quality, but left out of scoring.
-- Grain: same as stg_observations (station, observed_hour, variable).
--
-- flag is null when the reading looks fine, otherwise the first rule it breaks:
--   spike: the reading jumps away from BOTH neighbouring hours by at least the
--          threshold, in the same direction, and snaps back. A real front keeps
--          going one way, so it never trips this. Thresholds: 8 °C for
--          temperature, 50 km/h for wind. Examples at KMWN: -12, -24, -11 °C
--          (2026-01-22 10 UTC) and 57, 130, 76 km/h (2025-12-29 17 UTC).
--   stuck: the identical value for too many consecutive hours. Catches frozen
--          or failed sensors (Camp Muir's wind read 0.0 for at least a week in
--          December 2026). Limits sit just above the longest run in about 3 years of KMWN
--          data: wind 6 h (longest seen 5 h); temperature 24 h (longest seen
--          21 h; KMWN often reports whole degrees, and the summit can hold one
--          degree for most of a day in fog). Not applied to precipitation or
--          gusts, where repeated values are normal.
-- Neighbours only count if they are exactly one hour away; gaps break both rules.
create or replace table int_observations_checked as
with ordered as (
    select
        *,
        lag(value) over by_hour as previous_value,
        lead(value) over by_hour as next_value,
        observed_hour - lag(observed_hour) over by_hour as gap_before,
        lead(observed_hour) over by_hour - observed_hour as gap_after,
        -- Consecutive hours with the same value share a run_id.
        observed_hour
        - to_hours(row_number() over (partition by station, variable, value order by observed_hour))
            as run_id
    from stg_observations
    window by_hour as (partition by station, variable order by observed_hour)
),

with_rules as (
    select
        *,
        case variable
            when 'temperature' then 8
            when 'wind_speed' then 50
        end as spike_threshold,
        case variable
            when 'temperature' then 24
            when 'wind_speed' then 6
        end as stuck_hours,
        count(*) over (partition by station, variable, value, run_id) as run_hours
    from ordered
)

select
    station,
    observed_hour,
    observed_at,
    variable,
    value,
    case
        when
            spike_threshold is not null
            and gap_before = interval 1 hour
            and gap_after = interval 1 hour
            and (
                (value - previous_value >= spike_threshold and value - next_value >= spike_threshold)
                or (previous_value - value >= spike_threshold and next_value - value >= spike_threshold)
            )
            then 'spike'
        when run_hours >= stuck_hours then 'stuck'
    end as flag
from with_rules;
