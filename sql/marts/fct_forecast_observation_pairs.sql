-- Each forecast matched to what was observed at the same hour.
-- Grain: same as fct_forecasts, but only rows that have an observation.
--
-- The join goes through stg_locations, which says which station observes
-- each summit. Forecast valid_at and observed_hour are both whole UTC hours.
-- error = forecast - observed, so positive means the forecast was too high.
--
-- Only observations that passed the quality checks are used
-- (int_observations_checked, flag is null). What was left out is counted in
-- mart_observation_quality.
--
-- Known limit: METAR gusts are only reported when the wind is gusty, so
-- wind_gust pairs are biased toward gusty hours.
create or replace table fct_forecast_observation_pairs as
select
    forecasts.source,
    forecasts.dataset,
    forecasts.location,
    forecasts.model,
    forecasts.level,
    forecasts.variable,
    forecasts.issued_at,
    forecasts.lead_days,
    forecasts.valid_at,
    observations.station,
    forecasts.value as forecast_value,
    observations.value as observed_value,
    forecasts.value - observations.value as error
from fct_forecasts as forecasts
inner join stg_locations as locations
    on forecasts.location = locations.location
inner join int_observations_checked as observations
    on
        locations.obs_station = observations.station
        and forecasts.valid_at = observations.observed_hour
        and forecasts.variable = observations.variable
        and observations.flag is null;
