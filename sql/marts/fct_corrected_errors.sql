-- Test-period forecasts, raw and bias-corrected, with their errors.
-- Grain: one row per (dataset, location, model, level, variable, lead_days,
-- valid_at, correction).
--
-- correction = 'raw' | 'additive' | 'linear' | 'seasonal_linear'
-- (see mart_correction_parameters). seasonal_linear uses the parameters fitted
-- on the forecast hour's own season.
-- Only the test period (2025-01-01 on) is kept, so 'raw' here is scored on
-- the same hours as the corrections and the three can be compared directly.
-- Corrected wind is floored at 0, since negative wind speed is impossible.
create or replace table fct_corrected_errors as
with test_pairs as (
    select
        pairs.dataset,
        pairs.location,
        pairs.model,
        pairs.level,
        pairs.variable,
        pairs.lead_days,
        pairs.valid_at,
        pairs.forecast_value,
        pairs.observed_value,
        year_round.mean_error,
        year_round.intercept,
        year_round.slope,
        seasonal.intercept as seasonal_intercept,
        seasonal.slope as seasonal_slope
    from fct_forecast_observation_pairs as pairs
    inner join mart_correction_parameters as year_round
        on
            pairs.dataset = year_round.dataset
            and pairs.location = year_round.location
            and pairs.model = year_round.model
            and pairs.level = year_round.level
            and pairs.variable = year_round.variable
            and pairs.lead_days = year_round.lead_days
            and year_round.season = 'all'
    inner join mart_correction_parameters as seasonal
        on
            pairs.dataset = seasonal.dataset
            and pairs.location = seasonal.location
            and pairs.model = seasonal.model
            and pairs.level = seasonal.level
            and pairs.variable = seasonal.variable
            and pairs.lead_days = seasonal.lead_days
            and season_of(pairs.valid_at) = seasonal.season
    where pairs.valid_at >= timestamptz '2025-01-01 00:00:00+00'
),

corrected as (
    select
        test_pairs.*,
        corrections.correction,
        case corrections.correction
            when 'raw' then test_pairs.forecast_value
            when 'additive' then test_pairs.forecast_value - test_pairs.mean_error
            when 'linear' then test_pairs.intercept + test_pairs.slope * test_pairs.forecast_value
            when 'seasonal_linear'
                then test_pairs.seasonal_intercept + test_pairs.seasonal_slope * test_pairs.forecast_value
        end as unfloored_value
    from test_pairs
    cross join (values ('raw'), ('additive'), ('linear'), ('seasonal_linear')) as corrections (correction)
)

select
    dataset,
    location,
    model,
    level,
    variable,
    lead_days,
    valid_at,
    correction,
    observed_value,
    case
        when variable = 'wind_speed' then greatest(unfloored_value, 0)
        else unfloored_value
    end as corrected_value,
    corrected_value - observed_value as error
from corrected;
