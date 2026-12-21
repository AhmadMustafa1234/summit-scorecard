-- Test-period forecasts, raw and bias-corrected, with their errors.
-- Grain: one row per (dataset, location, model, level, variable, lead_days,
-- valid_at, correction).
--
-- correction = 'raw' | 'additive' | 'linear' (see mart_correction_parameters).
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
        parameters.mean_error,
        parameters.intercept,
        parameters.slope
    from fct_forecast_observation_pairs as pairs
    inner join mart_correction_parameters as parameters
        on
            pairs.dataset = parameters.dataset
            and pairs.location = parameters.location
            and pairs.model = parameters.model
            and pairs.level = parameters.level
            and pairs.variable = parameters.variable
            and pairs.lead_days = parameters.lead_days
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
        end as unfloored_value
    from test_pairs
    cross join (values ('raw'), ('additive'), ('linear')) as corrections (correction)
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
