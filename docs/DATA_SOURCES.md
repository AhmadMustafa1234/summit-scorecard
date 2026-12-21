# Data sources

Status meanings: **verified** = we called it and saw real data; **partial** = works but with a limit that matters; **unverified** = not called yet; **blocked** = called it and it can't give us what we need.

Evidence for each claim is a file in `data/raw/phase0/`, produced by `make probe` on 2026-12-20.

## Mount Washington reference point

- Summit coordinates used: 44.2706, -71.3033.
- KMWN station (NWS metadata): 44.27086, -71.30337, elevation 1908.7 m.

## Open-Meteo Previous Runs API

- Endpoint: `https://previous-runs-api.open-meteo.com/v1/forecast`
- Terms (read 2026-12-21): free tier is non-commercial only (no subscriptions or ads). Limits: under 10,000 calls a day, 5,000 an hour, 600 a minute and 300,000 a month. A request with more than 10 variables or more than 2 weeks of data counts as several calls (e.g. 15 variables over 2 weeks = 1.5 calls). License CC BY 4.0. Pages showing the data must link "Weather data by Open-Meteo.com".
- Our use: the backfill is about 650 counted calls in total; daily collection is about 15 calls a day.
- What we saw (`openmeteo_prevruns_surface.json`):
  - Returns hourly values in UTC when `timezone=UTC` is passed. Units: °C, km/h by default (knots with `wind_speed_unit=kn`).
  - Grid point returned: 44.2719, -71.3315, about 2.3 km west of the summit. Reported elevation 1908 m.
  - Models tested: `gfs_seamless`, `ecmwf_ifs025`, `gem_seamless`. Lead offsets tested: `_previous_day1` and `_previous_day3`.
  - `ecmwf_ifs025` `wind_gusts_10m_previous_day3` was null for all 96 hours. Gusts from that model aren't available at that lead.
- Backfill depth: 2024-01-01 returned all nulls. Days checked from 2024-03-01 through 2025-06-01 were complete (24/24 hours for GFS and ECMWF). The exact start date is **unknown**, somewhere between 2024-01-02 and 2024-03-01.
- Pressure levels:
  - `temperature_800hPa` and `wind_speed_800hPa` with no lead offset work (HTTP 200).
  - `temperature_800hPa_previous_day3` fails with HTTP 400: "invalid String value". **Pressure-level forecasts at fixed lead times can't be backfilled from this API.** We have to collect them daily ourselves, starting now.
  - `ecmwf_ifs025` returned null for 800 hPa wind. Which pressure levels each model offers is **to check**.
- Status: surface variables **verified**. Pressure-level backfill **blocked**. Pressure-level live collection **verified** (lead 0 only).

## NWS gridpoint forecast API (api.weather.gov)

- Endpoints: `/points/{lat},{lon}` → `/gridpoints/GYX/33,80` (raw numeric grid) and `/gridpoints/GYX/33,80/forecast/hourly` (text-friendly periods).
- Terms: public domain US government data. A User-Agent header is required.
- What we saw:
  - Office GYX (Gray, Maine), grid cell 33,80. Time zone metadata America/New_York.
  - **Grid cell elevation 1722 m, about 187 m below KMWN.** This is the elevation mismatch the brief warned about.
  - The raw gridpoint has SI units (degC, km_h-1) and validTime given as ISO intervals such as `2026-12-20T17:00:00+00:00/PT1H` or `.../PT5H`. Some values cover several hours, so they must be expanded to hourly.
  - The hourly product uses °F and strings like `"15 mph"`. **Use the raw gridpoint product, not the hourly one.**
  - About 7 days of forecast per pull (`validTimes` = `2026-12-20T17:00Z/P7DT8H`). `updateTime` gives the issue time.
- Backfill: none. Anything we don't collect is lost.
- Status: **verified**.

## Iowa Environmental Mesonet ASOS archive: KMWN observations

- Endpoint: `https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?station=MWN&...`
- Terms (mesonet.agron.iastate.edu/disclaimer.php, read 2026-12-21): "in the public domain and may be used freely by anyone for any lawful purpose". Crediting the Iowa Environmental Mesonet of Iowa State University "would be appreciated". No rate limits are stated. We make one small request a day.
- What we saw (`iem_asos_mwn.csv`): 49 rows for 2026-12-17..18 UTC (about one per hour, plus extra reports), reported at irregular minutes such as :47, :50, :53 and :55, not on the hour. Fields: temperature °F, wind knots, gust knots. Gust is `M` (missing) when no gust was reported.
- `day2=19` returned data through 2026-12-18 23:50, so the end date is exclusive.
- History depth: the IEM station record says the archive starts 1972-12-31, but it has holes (2005-01-15 returned no rows).
- 2024-01-01 to 2026-12-20 checked month by month, routine hourly reports (`report_type=3`): 90 to 100% of hours present every month (lowest 2025-04 and 2026-02 at about 90%). Missing temperature or wind values within present reports: 0 to 1 a month.
- **Gap found: 2026-12-20 has no routine reports at all** (checked 2026-12-21 03:27 UTC). Reports resume 2026-12-21 02:50 UTC.
- **`p01i` (hourly precipitation) is unusable at KMWN: it is 0.00 in every report from 2024-01 to 2026-12** (checked 2026-12-21). The summit's METARs carry no hourly precipitation amount, so IEM reports zero. It stays in the raw files but is not loaded. Next to check: the 6-hour (`6RRRR`) and 24-hour (`7RRRR`) precipitation groups in the raw METAR text (IEM `data=metar`). That check was blocked on 2026-12-21 because IEM was unreachable. Even with real amounts, the gauge under-catches blowing snow, so precipitation occurrence will be low confidence.
- Status: **verified**. Daily collection and a backfill from 2024-01-01 run through `pipeline/collect_observations.py`.

## Open-Meteo Forecast API (live, used by the daily collector)

- Endpoint: `https://api.open-meteo.com/v1/forecast`. Same terms as Previous Runs.
- Checked 2026-12-21 for all three summits (GFS, ECMWF IFS 0.25°, GEM): 192 hourly steps (8 days) per pull. Surface variables plus temperature, wind speed and geopotential height at 850, 800, 700 and 600 hPa.
- `ecmwf_ifs025` returns null for every 800 hPa variable. It has 850 and 700 hPa but no 800.
- Grid points and elevations returned:

| Location | Requested | Grid point returned | Elevation |
|---|---|---|---|
| Mount Washington | 44.2706, -71.3033 | 44.2719, -71.3315 | 1908 m |
| Mount Baker | 48.7767, -121.8144 | 48.7635, -121.8118 | 3258 m |
| Mount Rainier | 46.8529, -121.7604 | 46.8407, -121.7767 | 4380 m |

- The response has no model run time. The collector records `fetched_at_utc` instead, so the issue time is approximate.
- Status: **verified**.

## Open-Meteo Historical Forecast API (option, not used yet)

- Endpoint: `https://historical-forecast-api.open-meteo.com/v1/forecast`. Same terms as the other Open-Meteo APIs.
- What it is: a continuous past record built from the first hours of each model run, so roughly lead 0. **It has no lead-time offsets**, so it can't score forecasts by lead.
- Checked 2026-12-21 for Mount Washington, 2024-03-01..02: `gfs_seamless` returned 48/48 hours for `wind_speed_800hPa`, `temperature_800hPa`, `wind_speed_700hPa` and `wind_speed_10m`. `ecmwf_ifs025` returned 700 hPa and 10 m, but nothing at 800 hPa. Requests for 2022 and 2023 hung for over 5 minutes, so their depth is **unknown**.
- Why it matters: it can answer "which level best represents the summit (10 m, 800 hPa or 700 hPa)?" from about 3 years of data now, instead of waiting months for our daily pressure-level pulls.
- Status: **verified** for 2024. Not collected.

## NWS grid cells for all three summits

| Location | Office, grid cell | Grid cell elevation | Summit / station elevation | Gap |
|---|---|---|---|---|
| Mount Washington | GYX 33,80 | 1722 m | KMWN 1909 m | 187 m |
| Mount Baker | SEW 152,120 | 3070 m | summit about 3286 m | about 216 m |
| Mount Rainier | SEW 136,29 | 3890 m | summit about 4392 m | about 502 m |

Baker and Rainier summit elevations are commonly published figures, not values we measured.

## Cascades observations (data gate, deadline 2027-01-31)

Researched 2026-12-21 from public pages. **No Cascades data has been downloaded yet.**

Candidate stations, as listed on NWS Seattle's mountain forecast page (weather.gov/sew/mountainforecast). The page shows temperature, wind speed and gust for each. It says the stations are not owned or maintained by NWS, and as far as we know they are NWAC's.

| Station | ID | Elevation | Below its summit |
|---|---|---|---|
| Mount Rainier - Camp Muir | MU101 | 10,110 ft (about 3,080 m) | about 1,310 m |
| Mount Rainier - Sunrise (upper) | SUN69 | 6,880 ft (about 2,100 m) | about 2,290 m |
| Mount Rainier - Paradise | PVC54 | 5,400 ft (about 1,650 m) | about 2,750 m |
| Mount Baker - Pan Dome | MTB50 | 5,020 ft (about 1,530 m) | about 1,750 m |

What this means, honestly:
- **Camp Muir is the only station anywhere near summit height**, and it sits close to the 700 hPa level we already collect. It is the strongest candidate for the gate.
- **Baker has no high-elevation observations.** Pan Dome is a ski-area ridge station far below the summit. Baker forecasts can be collected but not verified at summit height. One option is to use error statistics from Camp Muir as a proxy for Baker, clearly labeled as a proxy.
- SNOTEL stations near both peaks (e.g. Wells Creek, Paradise) are mid-elevation, and the search did not confirm that any have wind sensors. They are a weak fallback for wind.

Ways to get the data:
1. **NWAC API:** by request to forecasters@nwac.us. Status: **requested 2026-12-21**, awaiting reply.
2. **NWAC portal CSV downloads:** allowed for manual backfill, by year and station. NWAC asks that the portal not be scraped. Status: **unverified**. Next step: Ahmad downloads one Camp Muir season by hand so we can see the columns.
3. **Synoptic Data (MesoWest):** account created 2026-12-21 with Ahmad's Drexel address as a **Weather API trial**. The token lives in the `SYNOPTIC_TOKEN` env var and is never committed. Verified by calls on 2026-12-21:
   - NWAC stations are served (network id 37): MU101 Camp Muir 10,110 ft, SUN69 Sunrise Upper 6,880 ft, PVC54 Paradise 5,400 ft, PVW54 Paradise Wind 5,380 ft, MTB50 Pan Dome 5,020 ft, MTB42 Heather Meadows 4,210 ft. Camp Muir's record starts 2006-10-07.
   - Endpoint `https://api.synopticdata.com/v2/stations/timeseries`, `vars=air_temp,wind_speed,wind_gust`, `units=metric`, `obtimezone=UTC`. Reports are hourly on the hour.
   - **The trial only serves the last ~7 days.** Requests for 2024-01, 2025-12, 2026-06 and 2026-12-08 were refused ("does not have access to the requested history"). Backfill needs Open Access or NWAC.
   - **Camp Muir wind is 0.0 for every hour from 2026-12-14 to 2026-12-20** while temperature varies and Sunrise and Pan Dome report real wind. That looks like an iced or failed anemometer, not calm air. Cause **unknown**. Zero winds will need a data test and a known-gaps entry like Mount Washington's.
   - PVC54 Paradise returns no wind at all; PVW54 is the wind station there.
   - Collector: `pipeline/collect_synoptic.py` (`make synoptic`). A first run on 2026-12-21 saved 2026-12-15..20 for all 4 stations, and a rerun fetched nothing.
   - **Terms** (synopticdata.com/tcs, read 2026-12-21): data from public sources is limited to "internal purposes unless prior written consent is received from Synoptic" (§2.2(d)(i)). Data from private sources can't be redistributed without written approval (§2.3(c)(iii)), but "summary statistics, summary plots, summary maps" may be posted if the raw data can't be extracted from them (§2.3(c)(ii)). Suggested credit: "Data Aggregated by Synoptic". The trial lasts 14 days, so it ends around 2027-01-04. Which class NWAC's stations fall in is **unknown**.
   - So **raw Synoptic files are git-ignored** and must never be in a repo that is or may become public. Publishing summary error statistics needs Synoptic's written OK, to be asked for in the Open Access conversation.
   - **Synoptic's reply (2026-12-21):** eligible for Open Access with the .edu address. Open Access = free API for one approved region, with **1 year of history counted back from each request**, 1 request at a time, renewed yearly. History before that (back to 2024) would need a student-discounted one-time fee: not pursued (one year is enough; budget $0-10/month). Program conditions (synopticdata.com/open-access-program, read 2026-12-21): credit "Weather observation data was provided by Synoptic Data PBC (synopticdata.com) through the Open Access Program", and share results in two or more ways (a website publishing the findings counts).
   - The program page doesn't address redistribution, so the general terms still apply: raw data stays out of the public repo, and permission to publish summary error statistics is asked for in the application.
   - **Approved 2026-12-21: Open Access for Washington State for 1 year**, for the approved research only. Verified the same day: history starts exactly one year back (2025-12-21 returned only its last 4 hours; 2025-12-15 was refused with code 403).
   - Required credit: research use: "This research utilized weather observations for X station/s from Y network/s and were obtained using the Synoptic Data Weather API". **Public website: "Weather observations aggregated by Synoptic Data", linking to https://synopticdata.com/**, on any page showing results built from this data.
   - Backfill run 2026-12-21 from 2025-12-22 (`python -m pipeline.collect_synoptic 2025-12-22`), saved on Ahmad's Mac only (git-ignored). Camp Muir: 364 days, hourly on the hour; Paradise Wind has no temperature sensor.
- **Open-Meteo `gfs_seamless`** (docs read 2026-12-21): "uses global NOAA GFS weather forecast and combines them with high-resolution RRFS forecasts" for North America (RRFS CONUS is 3 km). The docs don't say how far ahead the high-resolution part reaches; the jump in error after day 1 at both stations suggests about a day or two. **Unverified.**
4. Not to use: an unofficial `nwac` Python package on GitHub that downloads portal data. NWAC asks people not to scrape the portal, so we won't.

Gate status: (1) Cascades observations: **open**. Live Camp Muir data is verified through Synoptic, but there is no history yet and its winter wind sensor reads zero. (2) Free-air forecasts at 700 to 600 hPa: **live collection running since 2026-12-21. Backfill blocked**, since Open-Meteo Previous Runs has no pressure levels at lead offsets.

## Not yet checked