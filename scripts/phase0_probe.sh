#!/usr/bin/env bash
# Phase 0 feasibility probe for Mount Washington.
# Calls each source once and saves the raw response to data/raw/phase0/
# so we can inspect real payloads before designing any tables.
# Safe to rerun: it overwrites the same files.
set -euo pipefail

OUT="data/raw/phase0"
mkdir -p "$OUT"

LAT=44.2706
LON=-71.3033
# NWS requires a User-Agent that identifies the app and gives a contact, so
# they can reach us instead of blocking us. The contact comes from the
# NWS_CONTACT environment variable so it never sits in the code.
UA="summit-scorecard (${NWS_CONTACT:?Set NWS_CONTACT to a contact email, e.g. export NWS_CONTACT=you@example.com})"
OM="https://previous-runs-api.open-meteo.com/v1/forecast?latitude=$LAT&longitude=$LON&timezone=UTC"

echo "Open-Meteo Previous Runs: surface variables, lead offsets 0/1/3 days"
curl -sf "$OM&hourly=temperature_2m,temperature_2m_previous_day1,temperature_2m_previous_day3,wind_speed_10m,wind_speed_10m_previous_day3,wind_gusts_10m_previous_day3&models=gfs_seamless,ecmwf_ifs025,gem_seamless&past_days=3&forecast_days=1" \
  -o "$OUT/openmeteo_prevruns_surface.json"

echo "Open-Meteo Previous Runs: pressure level WITH lead offset (expected to fail, HTTP 400)"
curl -s "$OM&hourly=temperature_800hPa,temperature_800hPa_previous_day3&models=gfs_seamless&past_days=2&forecast_days=1" \
  -o "$OUT/openmeteo_prevruns_pressure.json" -w "  HTTP %{http_code}\n"

echo "Open-Meteo Previous Runs: pressure level, no lead offset"
curl -sf "$OM&hourly=temperature_800hPa,wind_speed_800hPa&models=gfs_seamless&past_days=1&forecast_days=1" \
  -o "$OUT/openmeteo_prevruns_pressure_day0.json"

echo "Open-Meteo Previous Runs: backfill depth check (2024-01-01, came back all null)"
curl -sf "$OM&hourly=temperature_2m_previous_day3&models=gfs_seamless&start_date=2024-01-01&end_date=2024-01-02" \
  -o "$OUT/openmeteo_prevruns_2024.json"

echo "Open-Meteo: 10 m and 800 hPa wind in knots for 2026-12-17..18 (to compare with KMWN)"
curl -sf "$OM&hourly=wind_speed_10m,wind_speed_10m_previous_day1,wind_speed_10m_previous_day3&models=gfs_seamless,ecmwf_ifs025&start_date=2026-12-17&end_date=2026-12-18&wind_speed_unit=kn" \
  -o "$OUT/openmeteo_prevruns_dec17_18_kn.json"
curl -sf "$OM&hourly=wind_speed_800hPa,temperature_800hPa&models=gfs_seamless,ecmwf_ifs025&start_date=2026-12-17&end_date=2026-12-18&wind_speed_unit=kn" \
  -o "$OUT/openmeteo_prevruns_800hpa_dec17_18_kn.json"

echo "NWS: point lookup -> gridpoint URLs"
curl -sf -A "$UA" "https://api.weather.gov/points/$LAT,$LON" -o "$OUT/nws_points.json"
GRID_URL=$(python3 -c "import json;print(json.load(open('$OUT/nws_points.json'))['properties']['forecastGridData'])")
HOURLY_URL=$(python3 -c "import json;print(json.load(open('$OUT/nws_points.json'))['properties']['forecastHourly'])")

echo "NWS: raw gridpoint forecast ($GRID_URL) and hourly forecast"
curl -sf -A "$UA" "$GRID_URL" -o "$OUT/nws_gridpoint.json"
curl -sf -A "$UA" "$HOURLY_URL" -o "$OUT/nws_hourly.json"

echo "NWS: KMWN station metadata"
curl -sf -A "$UA" "https://api.weather.gov/stations/KMWN" -o "$OUT/nws_station_kmwn.json"

echo "Iowa Environmental Mesonet: KMWN hourly obs, 2026-12-17..18 UTC"
curl -sf "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?station=MWN&data=tmpf&data=sknt&data=gust&year1=2026&month1=12&day1=17&year2=2026&month2=12&day2=19&tz=Etc/UTC&format=onlycomma&latlon=yes&elev=yes&missing=M&trace=T" \
  -o "$OUT/iem_asos_mwn.csv"

echo "Done. Files in $OUT"
