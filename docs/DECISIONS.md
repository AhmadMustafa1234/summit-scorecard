# Decisions

Newest at the bottom. Format: date, decision, alternatives considered, reason.

## 2026-12-20: Use the raw NWS gridpoint product, not `/forecast/hourly`

- Alternatives: the hourly forecast product.
- Reason: the gridpoint product has SI units and numeric values with explicit validity intervals. The hourly product uses °F and text like "15 mph", which we would have to parse. It also includes gusts and precipitation probability as separate series.

## 2026-12-20: Collect pressure-level forecasts daily from the start

- Alternatives: rely on the Open-Meteo backfill only.
- Reason: Previous Runs rejected `temperature_800hPa_previous_day3` (HTTP 400). Early KMWN comparisons suggest 10 m model wind badly underestimates summit wind. If pressure levels turn out to be the useful variables, every day we don't collect them is lost.

## 2026-12-20: Raw API responses saved untouched before any table design

- Alternatives: parse straight into tables.
- Reason: per the brief. Keeping raw files lets us re-derive staging tables if parsing changes, and it is the trace-back point for every dashboard number.

## 2026-12-20: uv bare project, no package yet

- Alternatives: the default `uv init` package layout (`src/` with a placeholder `main`).
- Reason: there's no Python code yet. A placeholder package would be a file with no reason to exist. We'll add structure when the first collector needs it.

## 2026-12-20: NWS contact read from the NWS_CONTACT environment variable

- Alternatives: hardcode the email in the script.
- Reason: keeps a personal email out of a repo that may go public. In GitHub Actions it will come from a repo secret.
