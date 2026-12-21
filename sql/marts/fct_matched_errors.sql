-- Errors restricted to hours that every candidate in a comparison covers,
-- so candidates are scored on exactly the same weather.
-- Grain: one row per (comparison, location, variable, lead_days, held_fixed,
-- candidate, valid_at).
--
-- Two comparisons:
--   models: which model is best at each lead? Candidates are models, at the
--           surface level, from the previous_runs backfill (leads 1-7 days).
--   levels: which vertical level represents the summit? Candidates are
--           levels within one model (held_fixed = the model), from the
--           historical record (about lead 0).
--   models_extended: every model in the past-forecast backfill, including ones
--           whose archive starts later (to 2025-02), as forecast. Matched hours
--           are limited to the window they all cover, so this answers "which
--           model is best lately", not over the full history.
--   corrected_models, corrected_levels: the same two questions after bias
--           correction. Candidates are '<model or level>/<correction>'
--           (raw, additive, linear), test period only (2025-01-01 on).
--           See fct_corrected_errors.
--
-- Gusts are left out: ECMWF has none in the backfill, and METAR gusts only
-- exist in gusty hours, so a matched gust comparison would be lopsided.
create or replace table fct_matched_errors as
with candidates as (
    select
        'models' as comparison,
        location,
        variable,
        lead_days,
        level as held_fixed,
        model as candidate,
        valid_at,
        error
    from fct_forecast_observation_pairs
    where
        dataset = 'previous_runs'
        and level = 'surface'
        and variable in ('temperature', 'wind_speed')
        and is_core_model(model)

    union all

    select
        'models_extended' as comparison,
        location,
        variable,
        lead_days,
        level as held_fixed,
        model as candidate,
        valid_at,
        error
    from fct_forecast_observation_pairs
    where
        dataset = 'previous_runs'
        and level = 'surface'
        and variable in ('temperature', 'wind_speed')
        and location = 'mount_washington'

    union all

    select
        'levels' as comparison,
        location,
        variable,
        lead_days,
        model as held_fixed,
        level as candidate,
        valid_at,
        error
    from fct_forecast_observation_pairs
    where
        dataset = 'historical'
        and variable in ('temperature', 'wind_speed')

    union all

    select
        'corrected_models' as comparison,
        location,
        variable,
        lead_days,
        level as held_fixed,
        model || '/' || correction as candidate,
        valid_at,
        error
    from fct_corrected_errors
    where dataset = 'previous_runs' and level = 'surface'

    union all

    select
        'corrected_levels' as comparison,
        location,
        variable,
        lead_days,
        model as held_fixed,
        level || '/' || correction as candidate,
        valid_at,
        error
    from fct_corrected_errors
    where dataset = 'historical'
),

candidates_per_group as (
    select
        comparison,
        location,
        variable,
        lead_days,
        held_fixed,
        count(distinct candidate) as n_candidates
    from candidates
    group by comparison, location, variable, lead_days, held_fixed
),

hours_covered_by_all as (
    select
        candidates.comparison,
        candidates.location,
        candidates.variable,
        candidates.lead_days,
        candidates.held_fixed,
        candidates.valid_at
    from candidates
    inner join candidates_per_group as groups
        on
            candidates.comparison = groups.comparison
            and candidates.location = groups.location
            and candidates.variable = groups.variable
            and candidates.lead_days = groups.lead_days
            and candidates.held_fixed = groups.held_fixed
    group by
        candidates.comparison,
        candidates.location,
        candidates.variable,
        candidates.lead_days,
        candidates.held_fixed,
        candidates.valid_at,
        groups.n_candidates
    having count(distinct candidates.candidate) = groups.n_candidates
)

select candidates.*
from candidates
semi join hours_covered_by_all as hours
    on
        candidates.comparison = hours.comparison
        and candidates.location = hours.location
        and candidates.variable = hours.variable
        and candidates.lead_days = hours.lead_days
        and candidates.held_fixed = hours.held_fixed
        and candidates.valid_at = hours.valid_at;
