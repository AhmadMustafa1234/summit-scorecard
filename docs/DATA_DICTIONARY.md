# Data dictionary

## Raw files (not tables)

`data/raw/<source>/<location>/<YYYY-MM-DD>.json.gz`, written by `pipeline/collect_forecasts.py`.

- Grain: one file per (source, location, UTC collection date). Rerunning the same day skips files that already exist.
- `source`: `nws` (raw gridpoint forecast) or `open_meteo` (forecast API, 3 models).
- `location`: `mount_washington`, `mount_baker` or `mount_rainier`.
- Each file is one JSON object:
  - `fetched_at_utc`: ISO timestamp of the fetch, with a time zone.
  - `url`: the exact URL fetched.
  - `response`: the API response, unchanged.

No tables exist yet. Per the brief, tables are designed only after we have looked at the raw responses in `data/raw/phase0/`.

Planned grains, from the brief (not built yet):
- Forecast: (source, model, location, issued_at or lead_time, valid_time, variable)
- Observation: (station, observed_at, variable)
