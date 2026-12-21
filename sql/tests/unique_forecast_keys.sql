-- No forecast value stored twice. A rerun of any collector must not add copies.
select
    source,
    dataset,
    location,
    model,
    level,
    variable,
    issued_at,
    lead_days,
    valid_at,
    count(*) as copies
from fct_forecasts
group by source, dataset, location, model, level, variable, issued_at, lead_days, valid_at
having count(*) > 1
