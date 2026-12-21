-- Gaps of more than 6 hours between temperature reports that are not
-- listed, with a reason, in data/reference/known_gaps.csv.
with hours as (
    select
        station,
        observed_hour as next_report,
        lag(observed_hour) over (partition by station order by observed_hour) as last_report
    from stg_observations
    where variable = 'temperature'
),

gaps as (
    select
        station,
        last_report,
        next_report
    from hours
    where next_report - last_report > interval 6 hour
),

known as (
    select
        station,
        gap_start,
        gap_end
    from read_csv(
        'data/reference/known_gaps.csv',
        header = true,
        columns = { 'station': 'VARCHAR', 'gap_start': 'TIMESTAMPTZ', 'gap_end': 'TIMESTAMPTZ', 'reason': 'VARCHAR' }
    )
)

select gaps.*
from gaps
anti join known
    on
        gaps.station = known.station
        and gaps.last_report = known.gap_start
        and gaps.next_report = known.gap_end
