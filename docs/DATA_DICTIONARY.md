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

`data/raw/iem_asos/<station>/<YYYY-MM-DD>.csv.gz`, written by `pipeline/collect_observations.py`.

- Grain: one file per (station, UTC observation date). Only finished days are saved. A day with no reports gets no file (a gap, not an empty file).
- Columns, exactly as IEM returns them: `station`, `valid` (UTC, "YYYY-MM-DD HH:MM"), `tmpf` (°F), `sknt` (knots), `gust` (knots), `p01i` (inches in the past hour). `M` = missing, `T` = trace.

No tables exist yet. Per the brief, tables are designed only after we have looked at the raw responses in `data/raw/phase0/`.

Planned grains, from the brief (not built yet):
- Forecast: (source, model, location, issued_at or lead_time, valid_time, variable)
- Observation: (station, observed_at, variable)
