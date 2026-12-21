-- The latest forecast for the coming days, corrected with what the scorecard
-- learned, plus how far off each model typically is at that lead.
-- Grain: one row per (location, model, variable, valid_at) from the most
-- recent daily pull.
--
-- Only locations with lead-specific corrections are included (backfilled
-- past forecasts with a 2024 training year: Mount Washington). Only the three
-- Open-Meteo models, 10 m wind and 2 m temperature, because those are what the
-- corrections were fitted and tested on.
--
-- corrected_value uses the seasonal linear correction for the forecast hour's
-- season and lead day (lead 0, the rest of today, uses the lead 1 fit).
-- typical_error is that model's out-of-sample mean absolute error after the
-- same correction (2025-26), at the same lead: a fair "give or take".
-- Daily-pull leads count from when we fetched; the corrections' leads count
-- from the model run. They differ by a few hours, which is small next to a day.
create or replace table mart_outlook as
with latest as (
    select
        location,
        max(issued_at) as issued_at
    from fct_forecasts
    where dataset = 'daily_pull' and source = 'open_meteo'
    group by location
),

forecasts as (
    select
        forecasts.location,
        forecasts.model,
        forecasts.variable,
        forecasts.issued_at,
        forecasts.valid_at,
        forecasts.lead_days,
        forecasts.value as raw_value,
        least(greatest(forecasts.lead_days, 1), 7) as fitted_lead
    from fct_forecasts as forecasts
    inner join latest
        on
            forecasts.location = latest.location
            and forecasts.issued_at = latest.issued_at
    where
        forecasts.dataset = 'daily_pull'
        and forecasts.source = 'open_meteo'
        and forecasts.level = 'surface'
        and forecasts.variable in ('temperature', 'wind_speed')
        and forecasts.valid_at >= forecasts.issued_at
)

select
    forecasts.location,
    forecasts.model,
    forecasts.variable,
    forecasts.issued_at,
    forecasts.valid_at,
    forecasts.lead_days,
    forecasts.raw_value,
    case
        when forecasts.variable = 'wind_speed'
            then greatest(parameters.intercept + parameters.slope * forecasts.raw_value, 0)
        else parameters.intercept + parameters.slope * forecasts.raw_value
    end as corrected_value,
    scores.mae as typical_error
from forecasts
inner join mart_correction_parameters as parameters
    on
        parameters.dataset = 'previous_runs'
        and forecasts.location = parameters.location
        and forecasts.model = parameters.model
        and parameters.level = 'surface'
        and forecasts.variable = parameters.variable
        and forecasts.fitted_lead = parameters.lead_days
        and season_of(forecasts.valid_at) = parameters.season
inner join mart_matched_scores as scores
    on
        scores.comparison = 'corrected_models'
        and forecasts.location = scores.location
        and forecasts.variable = scores.variable
        and forecasts.fitted_lead = scores.lead_days
        and forecasts.model || '/seasonal_linear' = scores.candidate;
