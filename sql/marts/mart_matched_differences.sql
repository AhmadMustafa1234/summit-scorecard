-- Is candidate A's MAE really different from candidate B's, or is it chance?
-- Grain: one row per (comparison, location, variable, lead_days, held_fixed,
-- candidate_a, candidate_b), with candidate_a < candidate_b alphabetically.
--
-- mae_difference = mae_a - mae_b on the matched hours (negative = A better).
-- ci_low and ci_high are a 95% interval from a week-block bootstrap:
--   1. Split the matched hours into calendar weeks counted from the group's
--      first day. Weeks, not days or hours, because forecast errors persist
--      for days at a time (a stuck pattern fools every run for a while).
--      Resampling smaller pieces would make the interval too narrow.
--   2. Draw that many weeks with replacement, 1,000 times, and recompute
--      the MAE difference each time.
--   3. The 2.5th and 97.5th percentiles of those 1,000 values are the interval.
-- The draws come from hash(), not random(), so every rebuild gives the same
-- numbers. A DuckDB upgrade could change hash() and move them slightly.
--
-- better = the candidate whose MAE is lower, but only when the interval
-- excludes zero; otherwise null (too close to call). With dozens of pairs
-- at 95%, expect a few borderline calls to be luck.
create or replace table mart_matched_differences as
with errors as (
    select
        concat_ws('|', comparison, location, variable, lead_days, held_fixed) as group_key,
        *,
        abs(error) as abs_error,
        cast(valid_at as date) as day
    from fct_matched_errors
),

matched_hours as (
    select distinct
        group_key,
        valid_at,
        day
    from errors
),

weeks as (
    select
        group_key,
        valid_at,
        floor(date_diff('day', min(day) over (partition by group_key), day) / 7) as calendar_week
    from matched_hours
),

numbered_weeks as (
    select
        group_key,
        valid_at,
        dense_rank() over (partition by group_key order by calendar_week) - 1 as week_number
    from weeks
),

weekly_pair_sums as (
    select
        a.group_key,
        a.candidate as candidate_a,
        b.candidate as candidate_b,
        numbered_weeks.week_number,
        sum(a.abs_error - b.abs_error) as difference_sum,
        sum(a.abs_error) as abs_error_sum_a,
        sum(b.abs_error) as abs_error_sum_b,
        count(*) as n_hours
    from errors as a
    inner join errors as b
        on
            a.group_key = b.group_key
            and a.valid_at = b.valid_at
            and a.candidate < b.candidate
    inner join numbered_weeks
        on
            a.group_key = numbered_weeks.group_key
            and a.valid_at = numbered_weeks.valid_at
    group by a.group_key, a.candidate, b.candidate, numbered_weeks.week_number
),

week_counts as (
    select
        group_key,
        max(week_number) + 1 as n_weeks
    from numbered_weeks
    group by group_key
),

-- How many times each week was drawn in each replicate.
draw_weights as (
    select
        week_counts.group_key,
        replicates.replicate,
        hash(week_counts.group_key, replicates.replicate, draws.draw) % week_counts.n_weeks as week_number,
        count(*) as times_drawn
    from week_counts
    cross join range(1000) as replicates (replicate)
    cross join range(week_counts.n_weeks) as draws (draw)
    group by all
),

replicate_differences as (
    select
        sums.group_key,
        sums.candidate_a,
        sums.candidate_b,
        weights.replicate,
        sum(weights.times_drawn * sums.difference_sum)
        / sum(weights.times_drawn * sums.n_hours) as mae_difference
    from weekly_pair_sums as sums
    inner join draw_weights as weights
        on
            sums.group_key = weights.group_key
            and sums.week_number = weights.week_number
    group by sums.group_key, sums.candidate_a, sums.candidate_b, weights.replicate
),

intervals as (
    select
        group_key,
        candidate_a,
        candidate_b,
        quantile_cont(mae_difference, 0.025) as ci_low,
        quantile_cont(mae_difference, 0.975) as ci_high
    from replicate_differences
    group by group_key, candidate_a, candidate_b
),

point_estimates as (
    select
        group_key,
        candidate_a,
        candidate_b,
        sum(n_hours) as n_hours,
        count(*) as n_weeks,
        sum(abs_error_sum_a) / sum(n_hours) as mae_a,
        sum(abs_error_sum_b) / sum(n_hours) as mae_b
    from weekly_pair_sums
    group by group_key, candidate_a, candidate_b
),

group_columns as (
    select distinct
        group_key,
        comparison,
        location,
        variable,
        lead_days,
        held_fixed
    from errors
)

select
    group_columns.comparison,
    group_columns.location,
    group_columns.variable,
    group_columns.lead_days,
    group_columns.held_fixed,
    point_estimates.candidate_a,
    point_estimates.candidate_b,
    point_estimates.n_hours,
    point_estimates.n_weeks,
    round(point_estimates.mae_a, 2) as mae_a,
    round(point_estimates.mae_b, 2) as mae_b,
    round(point_estimates.mae_a - point_estimates.mae_b, 2) as mae_difference,
    round(intervals.ci_low, 2) as ci_low,
    round(intervals.ci_high, 2) as ci_high,
    case
        when intervals.ci_high < 0 then point_estimates.candidate_a
        when intervals.ci_low > 0 then point_estimates.candidate_b
    end as better
from point_estimates
inner join intervals
    on
        point_estimates.group_key = intervals.group_key
        and point_estimates.candidate_a = intervals.candidate_a
        and point_estimates.candidate_b = intervals.candidate_b
inner join group_columns
    on point_estimates.group_key = group_columns.group_key;
