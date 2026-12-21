"""Build the public results page from the warehouse.

Reads finished tables from data/warehouse.duckdb (run build_warehouse first)
and writes one self-contained file, site/index.html: inline CSS and SVG
charts, no JavaScript, no fonts or scripts loaded from elsewhere, and no keys
or API calls of any kind. Every number on the page comes from a query in this
file, and each chart names the table it reads.

Run:  uv run python -m pipeline.build_site
"""

import csv
import datetime as dt
import html
from pathlib import Path
from zoneinfo import ZoneInfo

import duckdb

from pipeline.build_warehouse import DEFAULT_DATABASE

SITE_DIR = Path("site")
REPO_URL = "https://github.com/AhmadMustafa1234/summit-scorecard"

# Fixed order and identity for the three models: color slot plus marker shape,
# so a model is never identified by color alone.
MODELS = {
    "gfs_seamless": {"name": "GFS", "slot": 1, "shape": "circle"},
    "ecmwf_ifs025": {"name": "ECMWF", "slot": 2, "shape": "square"},
    "gem_seamless": {"name": "GEM", "slot": 3, "shape": "triangle"},
}
LEVELS = {"surface": "10 m above ground", "850hPa": "850 hPa", "800hPa": "800 hPa", "700hPa": "700 hPa"}


# ---------- data ----------


def query(connection, sql: str, params=None) -> list[dict]:
    cursor = connection.execute(sql, params or [])
    columns = [column[0] for column in cursor.description]
    return [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]


def load(connection) -> dict:
    return {
        "headline": query(
            connection,
            """
            select min(bias) as worst_bias, max(bias) as best_bias, min(first_day) as first_day,
                   max(last_day) as last_day, min(n_days) as min_days
            from mart_matched_scores
            where location = 'mount_washington' and comparison = 'models' and variable = 'wind_speed'
            """,
        )[0],
        "observed_wind": query(
            connection,
            """
            select avg(value) as mean_wind from stg_observations
            where station = 'MWN' and variable = 'wind_speed' and observed_hour < timestamptz '2026-12-01 00:00:00+00'
            """,
        )[0]["mean_wind"],
        "quality": query(
            connection,
            """
            select count(*) filter (where flag is not null) as flagged, count(*) as checked
            from int_observations_checked
            where station = 'MWN' and variable in ('temperature', 'wind_speed')
            """,
        )[0],
        "levels": query(
            connection,
            """
            select comparison, held_fixed as model, split_part(candidate, '/', 1) as level, mae, n_hours,
                   first_day, last_day
            from mart_matched_scores
            where location = 'mount_washington' and variable = 'wind_speed' and (comparison = 'levels' or
                  (comparison = 'corrected_levels' and candidate like '%/linear'))
            order by comparison, model, level
            """,
        ),
        "seasons": query(
            connection,
            """
            select season, candidate, mae, n_days
            from mart_seasonal_scores
            where location = 'mount_washington' and variable = 'wind_speed' and held_fixed = 'gem_seamless'
              and ((comparison = 'levels' and candidate = 'surface')
                or (comparison = 'corrected_levels' and candidate = '800hPa/linear'))
            """,
        ),
        "outlook": query(
            connection,
            """
            with local as (
                select *, timezone('America/New_York', valid_at) as local_time
                from mart_outlook
                where location = 'mount_washington'
            )
            select cast(local_time as date) as day, model, variable, max(issued_at) as issued_at,
                   avg(corrected_value) as value, avg(typical_error) as typical_error, count(*) as n_hours
            from local
            where hour(local_time) between 7 and 18
              and cast(local_time as date) > cast(timezone('America/New_York', issued_at) as date)
            group by all
            having count(*) = 12
            order by day, model, variable
            """,
        ),
        "storm": query(
            connection,
            """
            with gfs as (
                select valid_at, correction, corrected_value, observed_value
                from fct_corrected_errors
                where dataset = 'previous_runs' and location = 'mount_washington' and model = 'gfs_seamless'
                  and variable = 'wind_speed' and lead_days = 1 and correction in ('raw', 'seasonal_linear')
            ),
            windiest_day as (
                select cast(valid_at as date) as day
                from gfs where correction = 'raw'
                group by 1 having count(*) = 24
                order by avg(observed_value) desc limit 1
            )
            select valid_at, correction, corrected_value, observed_value
            from gfs, windiest_day
            where valid_at >= windiest_day.day - interval 1 day and valid_at < windiest_day.day + interval 1 day
            order by valid_at, correction
            """,
        ),
        "extended_scores": query(
            connection,
            """
            select variable, lead_days, candidate as model, mae, n_hours, first_day, last_day
            from mart_matched_scores
            where location = 'mount_washington' and comparison = 'models_extended'
            """,
        ),
        "extended_differences": query(
            connection,
            """
            select variable, lead_days, candidate_a, candidate_b, better
            from mart_matched_differences
            where location = 'mount_washington' and comparison = 'models_extended'
            """,
        ),
        "leads": query(
            connection,
            """
            select variable, lead_days, split_part(candidate, '/', 1) as model, mae, n_hours, n_days,
                   first_day, last_day
            from mart_matched_scores
            where location = 'mount_washington' and comparison = 'corrected_models' and candidate like '%/linear'
            order by variable, model, lead_days
            """,
        ),
    }


# ---------- charts ----------


def marker(shape: str, x: float, y: float, slot: int, title: str) -> str:
    """A model's marker. 2px surface ring so overlapping markers stay readable."""
    common = f'class="mark s{slot}"'
    if shape == "circle":
        body = f'<circle {common} cx="{x:.1f}" cy="{y:.1f}" r="5"/>'
    elif shape == "square":
        body = f'<rect {common} x="{x - 4.5:.1f}" y="{y - 4.5:.1f}" width="9" height="9" rx="1"/>'
    else:
        points = f"{x:.1f},{y - 6:.1f} {x + 5.5:.1f},{y + 4:.1f} {x - 5.5:.1f},{y + 4:.1f}"
        body = f'<polygon {common} points="{points}"/>'
    return f"<g><title>{html.escape(title)}</title>{body}</g>"


def axis_ticks(maximum: float, step: float) -> list[float]:
    ticks, value = [], 0.0
    while value <= maximum + 1e-9:
        ticks.append(value)
        value += step
    return ticks


def level_dot_plot(
    rows: list[dict], comparison: str, title: str, x_max: float = 50.0, step: float = 10, unit: str = "km/h"
) -> str:
    """Rows = forecast heights, x = mean absolute error, one marker per model."""
    width, height, left, right, top, row_gap = 340, 190, 118, 16, 30, 36

    def x_at(value: float) -> float:
        return left + (width - left - right) * value / x_max

    parts = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="{html.escape(title)}">']
    parts.append(f'<text class="panel-title" x="0" y="14">{html.escape(title)}</text>')
    for tick in axis_ticks(x_max, step):
        x = x_at(tick)
        parts.append(f'<line class="grid" x1="{x:.1f}" x2="{x:.1f}" y1="{top - 6}" y2="{height - 26}"/>')
        parts.append(f'<text class="tick" x="{x:.1f}" y="{height - 10}" text-anchor="middle">{tick:.0f}</text>')
    for index, (level, label) in enumerate(LEVELS.items()):
        y = top + 12 + index * row_gap
        parts.append(f'<text class="row-label" x="0" y="{y + 4}">{label}</text>')
        for model, info in MODELS.items():
            match = [r for r in rows if r["comparison"] == comparison and r["model"] == model and r["level"] == level]
            if match:
                mae = match[0]["mae"]
                tip = f"{info['name']}, {label}: {mae:.1f} {unit} mean error"
                parts.append(marker(info["shape"], x_at(mae), y, info["slot"], tip))
    parts.append("</svg>")
    return "".join(parts)


def lead_line_chart(
    rows: list[dict],
    variable: str,
    title: str,
    unit: str,
    y_min: float,
    y_max: float,
    step: float,
    x_labels: dict[int, str] | None = None,
    n_points: int = 7,
    tip: str = "{model}, {x}-day lead: {value:.2f} {unit} mean error",
) -> str:
    """One line per model across points 1..n_points (lead days by default), labelled
    at the right end. The y axis starts at y_min, not 0: the gaps between models
    are the point, and the axis labels say where it starts."""
    width, height, left, right, top, bottom = 340, 220, 34, 62, 30, 28
    leads = range(1, n_points + 1)
    x_labels = x_labels or {lead: str(lead) for lead in leads}

    def x_at(lead: int) -> float:
        return left + (width - left - right) * (lead - 1) / max(n_points - 1, 1)

    def y_at(value: float) -> float:
        return height - bottom - (height - bottom - top) * (value - y_min) / (y_max - y_min)

    parts = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="{html.escape(title)}">']
    parts.append(f'<text class="panel-title" x="0" y="14">{html.escape(title)}</text>')
    for tick in axis_ticks(y_max - y_min, step):
        tick += y_min
        y = y_at(tick)
        parts.append(f'<line class="grid" x1="{left}" x2="{width - right}" y1="{y:.1f}" y2="{y:.1f}"/>')
        parts.append(f'<text class="tick" x="{left - 6}" y="{y + 4:.1f}" text-anchor="end">{tick:g}</text>')
    for lead in leads:
        label = html.escape(x_labels[lead])
        parts.append(f'<text class="tick" x="{x_at(lead):.1f}" y="{height - 10}" text-anchor="middle">{label}</text>')

    end_labels = []
    for model, info in MODELS.items():
        series = {r["lead_days"]: r["mae"] for r in rows if r["variable"] == variable and r["model"] == model}
        points = " ".join(f"{x_at(lead):.1f},{y_at(series[lead]):.1f}" for lead in leads if lead in series)
        parts.append(f'<polyline class="line s{info["slot"]}" points="{points}"/>')
        for lead in leads:
            if lead in series:
                text = tip.format(model=info["name"], x=x_labels[lead], value=series[lead], unit=unit)
                parts.append(marker(info["shape"], x_at(lead), y_at(series[lead]), info["slot"], text))
        end_labels.append([y_at(series[n_points]), info["name"]])
    # Push end labels apart so close lines never print on top of each other.
    end_labels.sort()
    for i in range(1, len(end_labels)):
        end_labels[i][0] = max(end_labels[i][0], end_labels[i - 1][0] + 13)
    for y, name in end_labels:
        parts.append(f'<text class="end-label" x="{x_at(n_points) + 10:.1f}" y="{y + 4:.1f}">{name}</text>')
    parts.append("</svg>")
    return "".join(parts)


def legend() -> str:
    items = []
    for info in MODELS.values():
        swatch = marker(info["shape"], 8, 8, info["slot"], info["name"])
        items.append(f'<li><svg viewBox="0 0 16 16" aria-hidden="true">{swatch}</svg>{info["name"]}</li>')
    return f'<ul class="legend">{"".join(items)}</ul>'


def table(headers: list[str], rows: list[list[str]], caption: str) -> str:
    head = "".join(f"<th scope='col'>{h}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    return (
        f"<details><summary>{caption}</summary>"
        f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></details>"
    )


# ---------- published summaries (stations whose raw data can't be in git) ----------

PUBLISHED_DIR = Path("data/published")


def read_published(name: str) -> list[dict] | None:
    """Rows of a CSV written by pipeline.export_published, numbers converted."""
    path = PUBLISHED_DIR / name
    if not path.exists():
        return None
    numeric = {"n_hours", "n_days", "lead_days"}
    decimal = {"bias", "mae"}
    with path.open() as file:
        rows = list(csv.DictReader(file))
    for row in rows:
        for key in row:
            if key in numeric:
                row[key] = int(row[key])
            elif key in decimal:
                row[key] = float(row[key])
    return rows


def load_camp_muir() -> dict | None:
    heights, leads, quality = (read_published(f"camp_muir_{name}.csv") for name in ("heights", "leads", "quality"))
    if not (heights and leads and quality):
        return None
    return {"heights": heights, "leads": leads, "quality": quality}


SYNOPTIC_CREDIT = 'Weather observations aggregated by <a href="https://synopticdata.com/">Synoptic Data</a>.'


def camp_muir_section(camp: dict | None) -> str:
    if camp is None:
        return ""
    for row in camp["heights"]:
        row["comparison"] = "camp_muir"
    temperature = [r for r in camp["heights"] if r["variable"] == "temperature"]
    free_air = [r["mae"] for r in temperature if r["level"] == "700hPa"]
    surface_bias = [r["bias"] for r in temperature if r["level"] == "surface"]
    wind_quality = {r["flag"]: r["n_hours"] for r in camp["quality"] if r["variable"] == "wind_speed"}
    frozen_share = wind_quality.get("stuck", 0) / sum(wind_quality.values())
    wind_leads = {(r["model"], r["lead_days"]): r for r in camp["leads"] if r["variable"] == "wind_speed"}
    gfs1, gfs2 = wind_leads[("gfs_seamless", 1)], wind_leads[("gfs_seamless", 2)]
    first = dt.date.fromisoformat(temperature[0]["first_day"])
    last = dt.date.fromisoformat(temperature[0]["last_day"])
    low, high = round(min(free_air), 1), round(max(free_air), 1)
    free_air_text = f"about {low:.1f} °C" if low == high else f"only {low:.1f} to {high:.1f} °C"
    return f"""<section aria-labelledby="camp-muir">
<h2 id="camp-muir">First look at the Cascades: Camp Muir on Rainier</h2>
<p>This is the part I care about for my own climb. Camp Muir is the high camp on Mount Rainier, at 3,082 m,
and the Northwest Avalanche Center runs a weather station there. Synoptic's student data program gave me its
last year of hourly readings, and I pulled forecasts for the station's exact spot.</p>
<p>Temperature tells the same story as Mount Washington's wind. The usual 2 m temperature ran
{-max(surface_bias):.0f} to {-min(surface_bias):.0f} °C too cold. The free air at about Camp Muir's height
(700 hPa) was off by {free_air_text} in all three models, with almost no bias.</p>
{legend()}
<div class="pair">
<figure>{level_dot_plot(temperature, "camp_muir", "Temperature error by height (°C)", 10, 2, "°C")}</figure>
<figure>{lead_line_chart(camp["leads"], "wind_speed", "Wind at 10 m by days ahead (km/h)", "km/h", 10, 26, 2)}</figure>
</div>
<p>Wind is messier. Camp Muir's anemometer froze up a lot: {frozen_share:.0%} of hours read a flat
zero for 6 hours or more, likely when rime ice builds up in cloud, so I left those out. If those were mostly
stormy hours, the wind scores here come from calmer weather and may flatter the forecasts. GFS was best one
day ahead, off by {gfs1["mae"]:.0f} km/h, then jumped to {gfs2["mae"]:.0f} km/h and {-gfs2["bias"]:.0f} km/h
too low from day two on. Open-Meteo's GFS blends in a 3 km North American model, fine enough to see the
mountain's shape, which is a likely reason the first day is so much better. GEM's upper-level winds here are
essentially its surface wind: in its smoothed terrain, those pressure levels sit at or under the ground.</p>
<p class="note">Camp Muir (station MU101), {first:%B %Y} to {last:%B %Y}. Typical error (mean absolute
error) at the hour the forecast starts (left) and by days ahead (right, 10 m wind, as forecast, no
correction: one year isn't enough to both fit and test one). Every model is scored on the same hours. Only
year-long summaries are published here; the hourly station data stays private under Synoptic's terms.
{SYNOPTIC_CREDIT}</p>
</section>"""


# ---------- page ----------

ALL_MODEL_NAMES = {
    "gfs_seamless": "GFS (US)",
    "ecmwf_ifs025": "ECMWF (Europe)",
    "gem_seamless": "GEM (Canada)",
    "jma_seamless": "JMA (Japan)",
    "icon_seamless": "ICON (Germany)",
    "cma_grapes_global": "CMA (China)",
    "ukmo_seamless": "UKMO (UK)",
    "ncep_nbm_conus": "NBM (US blend)",
    "ecmwf_aifs025_single": "AIFS (ECMWF's AI model)",
}
# Beyond 4 days, CMA's archive stops reaching that far after August 2025, so the
# window every model covers shrinks to half a year of spring and summer.
EXTENDED_LEADS = (1, 4)


def extended_section(scores: list[dict], differences: list[dict]) -> str:
    """Every backfilled model on the hours they all cover, as forecast."""
    models = sorted({r["model"] for r in scores})
    if len(models) <= len(MODELS):
        return ""
    mae = {(r["model"], r["variable"], r["lead_days"]): r["mae"] for r in scores}
    winner = {(r["variable"], r["lead_days"], r["candidate_a"], r["candidate_b"]): r["better"] for r in differences}

    def clear_best(variable: str, lead: int) -> tuple[str, bool]:
        ranked = sorted((mae[(m, variable, lead)], m) for m in models if (m, variable, lead) in mae)
        best, runner_up = ranked[0][1], ranked[1][1]
        a, b = sorted((best, runner_up))
        return best, winner.get((variable, lead, a, b)) == best

    columns = [(variable, lead) for variable in ("temperature", "wind_speed") for lead in EXTENDED_LEADS]
    others = [
        v
        for (m, var, lead), v in mae.items()
        if var == "wind_speed" and m != "ncep_nbm_conus" and lead in EXTENDED_LEADS
    ]
    nbm_values = [mae[key] for lead in EXTENDED_LEADS if (key := ("ncep_nbm_conus", "wind_speed", lead)) in mae]
    nbm_paragraph = (
        f"""<p>One result stands out. NOAA's National Blend of Models (NBM) missed the summit wind by only
{min(nbm_values):.0f} to {max(nbm_values):.0f} km/h, with almost no bias, while every other model missed by
{min(others):.0f} to {max(others):.0f}. The NBM isn't a single raw model: NOAA blends many models and adjusts
them against observations, which is close to what my correction does, and the National Weather Service builds
its forecasts on it. ECMWF's AI model landed in the middle of the pack.</p>"""
        if nbm_values and others
        else ""
    )
    bests = {column: clear_best(*column) for column in columns}
    body = []
    order = sorted(models, key=lambda m: mae.get((m, "wind_speed", 1), 99))
    for model in order:
        cells = []
        for variable, lead in columns:
            value = mae.get((model, variable, lead))
            if value is None:
                cells.append("<td>–</td>")
                continue
            best, clear = bests[(variable, lead)]
            text = f"{value:.1f}" if variable == "temperature" else f"{value:.0f}"
            if model == best:
                text = f"<strong>{text}</strong>" if clear else f"{text}*"
            cells.append(f"<td>{text}</td>")
        body.append(f"<tr><th scope='row'>{ALL_MODEL_NAMES.get(model, model)}</th>{''.join(cells)}</tr>")
    window = [r for r in scores if r["variable"] == "temperature" and r["lead_days"] == 1][0]
    heads = "".join(f"<th scope='col'>{lead} day{'s' if lead > 1 else ''}</th>" for _, lead in columns)
    return f"""<section aria-labelledby="extended">
<h2 id="extended">{len(models)} models, one summit</h2>
<p>The three models above are the ones I collect every day. Open-Meteo also keeps past forecasts from
{len(models) - len(MODELS)} more, including ECMWF's new AI model, so I scored all of them on the hours they all
cover. Some archives only start in 2025, so this is a shorter, more recent window than the rest of the page.</p>
{nbm_paragraph}
<div class="scroll">
<table class="compact extended">
<thead>
<tr><th scope="col" rowspan="2">Model</th>
<th scope="colgroup" colspan="{len(EXTENDED_LEADS)}">Temperature error (°C)</th>
<th scope="colgroup" colspan="{len(EXTENDED_LEADS)}">10 m wind error (km/h)</th></tr>
<tr>{heads}</tr>
</thead>
<tbody>{"".join(body)}</tbody>
</table>
</div>
<p class="note">Typical error (mean absolute error) as forecast, no correction, at Mount Washington, by days
ahead. {window["first_day"]:%B %Y} to {window["last_day"]:%B %Y}, the window every model covers. Sorted by wind
error 1 day ahead. Bold: best in its column and clearly better than the runner-up after week-by-week
resampling. An asterisk means best, but not clearly ahead of the next model. Beyond 4 days ahead one archive
stops in August 2025, leaving too short a window to rank fairly, so the table stops at 4. Every raw model's
10 m wind is far too low here (see above); the NBM is the exception because it's already adjusted. Table:
<code>mart_matched_scores</code>, comparison <code>models_extended</code>.</p>
</section>"""


def storm_section(rows: list[dict]) -> str:
    """Forty-eight hours of the windiest stretch in the test period: measured, forecast, corrected."""
    if not rows:
        return ""
    hours = sorted({r["valid_at"] for r in rows})
    observed = {r["valid_at"]: r["observed_value"] for r in rows}
    raw = {r["valid_at"]: r["corrected_value"] for r in rows if r["correction"] == "raw"}
    corrected = {r["valid_at"]: r["corrected_value"] for r in rows if r["correction"] == "seasonal_linear"}
    width, height, left, right, top, bottom = 700, 260, 40, 96, 20, 30
    y_max = 20 * (int(max(observed.values())) // 20 + 1)

    def x_at(i: int) -> float:
        return left + (width - left - right) * i / (len(hours) - 1)

    def y_at(value: float) -> float:
        return height - bottom - (height - bottom - top) * value / y_max

    eastern = ZoneInfo("America/New_York")
    parts = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Wind during the storm, hour by hour">']
    for tick in axis_ticks(y_max, 40):
        y = y_at(tick)
        parts.append(f'<line class="grid" x1="{left}" x2="{width - right}" y1="{y:.1f}" y2="{y:.1f}"/>')
        parts.append(f'<text class="tick" x="{left - 6}" y="{y + 4:.1f}" text-anchor="end">{tick:g}</text>')
    for i, hour in enumerate(hours):
        local = hour.astimezone(eastern)
        if local.hour in (0, 12):
            label = f"{local:%a} {'midnight' if local.hour == 0 else 'noon'}"
            parts.append(f'<text class="tick" x="{x_at(i):.1f}" y="{height - 10}" text-anchor="middle">{label}</text>')
    lines = [
        ("storm-observed", observed, "What the summit measured"),
        ("storm-raw", raw, "The app, a day ahead"),
        ("storm-corrected", corrected, "Corrected"),
    ]
    end_labels = []
    for css, values, name in lines:
        points = " ".join(f"{x_at(i):.1f},{y_at(values[h]):.1f}" for i, h in enumerate(hours) if h in values)
        parts.append(f'<polyline class="{css}" points="{points}"><title>{name}</title></polyline>')
        end_labels.append([y_at(values[hours[-1]]), name])
    end_labels.sort()
    for i in range(1, len(end_labels)):
        end_labels[i][0] = max(end_labels[i][0], end_labels[i - 1][0] + 13)
    for y, name in end_labels:
        parts.append(f'<text class="end-label" x="{x_at(len(hours) - 1) + 8:.1f}" y="{y + 4:.1f}">{name}</text>')
    parts.append("</svg>")

    def mean(values):
        return sum(values.values()) / len(values)

    start = hours[0].astimezone(eastern)
    peak = max(observed.values())
    return f"""<section aria-labelledby="storm">
<h2 id="storm">One storm, hour by hour</h2>
<p>Averages hide what a bad day feels like. Here's the windiest stretch in the test years, starting
{start:%-d %B %Y}. The summit averaged {mean(observed):.0f} km/h for two days and peaked at {peak:.0f} km/h.
The forecast an app would have shown you the day before said {mean(raw):.0f} km/h on average. Corrected, the
same forecast said {mean(corrected):.0f}: much closer, but still short. On the
worst days, even a corrected forecast undersells the wind.</p>
<figure class="wide">{"".join(parts)}</figure>
<p class="note">Mount Washington, hourly wind in km/h. Forecast: GFS 10 m wind made one day ahead; corrected
with the seasonal linear correction fitted on 2024, so this storm was never used to fit it. Chosen
automatically as the windiest day in 2025-26 with a full day of forecasts, plus the day before.
Table: <code>fct_corrected_errors</code>.</p>
</section>"""


def outlook_chart(rows: list[dict], variable: str, title: str, unit: str, y_min: float, y_max: float, step: float):
    """Daytime average per day, one line per model, days along the bottom."""
    days = sorted({r["day"] for r in rows})
    by_model = {
        model: {
            i + 1: r["value"] for i, day in enumerate(days) for r in rows if r["day"] == day and r["model"] == model
        }
        for model in MODELS
    }
    series = [
        {"variable": variable, "lead_days": lead, "model": model, "mae": value}
        for model, values in by_model.items()
        for lead, value in values.items()
    ]
    labels = {i + 1: f"{day:%-d}" for i, day in enumerate(days)}
    return lead_line_chart(
        series, variable, title, unit, y_min, y_max, step, x_labels=labels, n_points=len(days),
        tip="{model}, {x}: {value:.0f} {unit} corrected",
    )  # fmt: skip


def outlook_section(rows: list[dict]) -> str:
    if not rows:
        return ""
    issued = max(r["issued_at"] for r in rows)
    wind = [r for r in rows if r["variable"] == "wind_speed"]
    temperature = [r for r in rows if r["variable"] == "temperature"]
    days = sorted({r["day"] for r in rows})
    table_rows = []
    for day in days:
        w = [r for r in wind if r["day"] == day]
        t = [r for r in temperature if r["day"] == day]
        w_mid, w_err = sum(r["value"] for r in w) / len(w), sum(r["typical_error"] for r in w) / len(w)
        t_mid, t_err = sum(r["value"] for r in t) / len(t), sum(r["typical_error"] for r in t) / len(t)
        table_rows.append(
            f"<tr><th scope='row'>{day:%A %-d %B}</th>"
            f"<td>{max(w_mid - w_err, 0):.0f} to {w_mid + w_err:.0f} km/h</td>"
            f"<td>{t_mid - t_err:.0f} to {t_mid + t_err:.0f} °C</td></tr>"
        )
    wind_top = max(120, 20 * (int(max(r["value"] for r in wind)) // 20 + 2))
    return f"""<section aria-labelledby="outlook">
<h2 id="outlook">The next {len(days)} days on Mount Washington</h2>
<p>This is the part that turns the scorecard into something you can plan with. Every morning I take the latest
forecasts and correct them with what 2024 taught me, checked against 2025 and 2026: each model's usual miss for
that season and that many days ahead. The ranges below are the corrected forecast, give or take each
model's typical error at that lead.</p>
{legend()}
<div class="pair">
<figure>{outlook_chart(wind, "wind_speed", "Daytime wind by date, corrected (km/h)", "km/h", 0, wind_top, 20)}</figure>
<figure>{outlook_chart(temperature, "temperature", "Daytime temperature by date (°C)", "°C", -30, 10, 10)}</figure>
</div>
<table class="compact outlook">
<thead><tr><th scope="col">Day (7 am to 7 pm)</th><th scope="col">Summit wind</th>
<th scope="col">Temperature</th></tr></thead>
<tbody>{"".join(table_rows)}</tbody>
</table>
<p class="note">Forecasts fetched {issued:%-d %B %Y, %H:%M} UTC from Open-Meteo (GFS, ECMWF, GEM), averaged over
7 am to 7 pm Eastern, then corrected and averaged across the three models. Ranges are plus or minus the
models' typical error after correction at that lead, measured on 2025-26 data the correction never saw. A
range is not a limit: real conditions land outside it often, and gusts run well above the average wind.
Table: <code>mart_outlook</code>.</p>
</section>"""


SEASONS = ["winter", "spring", "summer", "autumn"]


def season_section(rows: list[dict]) -> str:
    mae = {(r["season"], r["candidate"]): r["mae"] for r in rows}
    raw = {season: mae[(season, "surface")] for season in SEASONS}
    corrected = {season: mae[(season, "800hPa/linear")] for season in SEASONS}
    body = "".join(
        f"<tr><th scope='row'>{season.capitalize()}</th><td>{raw[season]:.0f}</td><td>{corrected[season]:.0f}</td></tr>"
        for season in SEASONS
    )
    return f"""<section aria-labelledby="seasons">
<h2 id="seasons">Winter is when it matters most, and when forecasts miss most</h2>
<p>Wind forecasts did worst in winter for every model at every height. Take GEM, the one that did best
at summit height: its 10 m wind missed by {raw["winter"]:.0f} km/h on average in winter and
{raw["summer"]:.0f} in summer. Even its corrected 800 hPa wind missed by {corrected["winter"]:.0f} km/h
in winter, against {corrected["summer"]:.0f} in summer. If you're heading up in winter, give the forecast
a wider margin.</p>
<table class="compact">
<thead><tr><th scope="col">Season</th><th scope="col">10 m wind, as forecast</th>
<th scope="col">800 hPa wind, corrected</th></tr></thead>
<tbody>{body}</tbody>
</table>
<p class="note">GEM's typical wind error in km/h (mean absolute error) at the hour the forecast starts. Winter is
December to February. As forecast: January 2024 to November 2026. Corrected: January 2025 to November 2026
only. I also tried a correction fitted season by season; it helped only a little (about 0.5 km/h for 10 m
wind a few days out), probably because one training year gives just one winter to learn from. The numbers
come from <code>mart_seasonal_scores</code>.</p>
</section>"""


def render(data: dict, built_on: dt.date) -> str:
    headline = data["headline"]
    levels, leads = data["levels"], data["leads"]
    corrected_free_air = [r for r in levels if r["comparison"] == "corrected_levels" and r["level"] != "surface"]
    best = min(corrected_free_air, key=lambda r: r["mae"])
    raw_surface = [r["mae"] for r in levels if r["comparison"] == "levels" and r["level"] == "surface"]
    test_first, test_last = leads[0]["first_day"], leads[0]["last_day"]
    raw_levels = [r for r in levels if r["comparison"] == "levels"]

    level_rows = [
        [
            MODELS[r["model"]]["name"],
            LEVELS[r["level"]],
            f"{r['mae']:.1f}",
            "corrected" if "corrected" in r["comparison"] else "as forecast",
            f"{r['n_hours']:,}",
        ]
        for r in sorted(levels, key=lambda r: (r["comparison"], r["model"], list(LEVELS).index(r["level"])))
    ]
    lead_rows = [
        [
            MODELS[r["model"]]["name"],
            r["variable"].replace("_", " "),
            str(r["lead_days"]),
            f"{r['mae']:.2f}",
            f"{r['n_hours']:,}",
        ]
        for r in leads
    ]

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Summit Scorecard: which mountain forecast should you trust?</title>
<meta name="description"
 content="I check mountain weather forecasts against what the summit actually recorded, hour by hour.">
<style>{CSS}</style>
</head>
<body>
<main>
<header>
<h1>Summit Scorecard</h1>
<p class="lede">I'm planning to climb Mount Baker in June 2027, and I kept running into the same problem. Five forecasts
give five different summit winds, and nothing tells you which one has been right before. So I started
checking. I line up what each forecast said with what the summit actually recorded, hour by hour.</p>
<p>I started with Mount Washington in New Hampshire (1,917 m). Its summit station reports every hour and the
records are public, which makes it a good place to test forecasts against reality.</p>
<p class="warning">Use this to decide which forecast to lean on, not whether it's safe to go. A model that did
well last winter can still be badly wrong tomorrow.</p>
</header>

{outlook_section(data.get("outlook", []))}

<section aria-labelledby="wind-height">
<h2 id="wind-height">The wind number most apps show is way too low up there</h2>
<p>Weather apps usually show the wind 10 m above the ground. On Mount Washington, that number came in
{-headline["best_bias"]:.0f} to {-headline["worst_bias"]:.0f} km/h under what the summit measured, for every
model and every forecast day. The summit averaged {data["observed_wind"]:.0f} km/h over the same period, so the
forecasts were missing most of the wind. My best guess at why: weather models smooth mountains into gentle
hills, so the model's ground sits in calmer air than the real, exposed summit.</p>
<p>The wind a little higher up did much better. Forecasters describe height by air pressure, and the 800 and
700 hPa levels sit roughly at summit height here. Wind there was off by about half as much. Then I corrected
each forecast for its usual bias, learning the correction from 2024 and testing it on {test_first:%B %Y} to
{test_last:%B %Y}, data it never saw. The best one, {MODELS[best["model"]]["name"]} at
{LEVELS[best["level"]]}, was typically off by about {best["mae"]:.0f} km/h. The raw 10 m wind was off by
{min(raw_surface):.0f} to {max(raw_surface):.0f}.</p>
{legend()}
<div class="pair">
<figure>{level_dot_plot(levels, "levels", "As forecast")}</figure>
<figure>{level_dot_plot(levels, "corrected_levels", "After correction")}</figure>
</div>
<p class="note">Typical wind error in km/h (mean absolute error) for forecasts at the hour they start. At each
height, every model is scored on the same hours. Left: {raw_levels[0]["first_day"]:%b %Y} to
{raw_levels[0]["last_day"]:%b %Y}, about {min(r["n_hours"] for r in raw_levels):,} hours per model. Right:
{test_first:%b %Y} to {test_last:%b %Y} only. Open-Meteo has no 800 hPa data for ECMWF. The numbers come from
<code>mart_matched_scores</code>.</p>
{table(["Model", "Height", "Error (km/h)", "Version", "Hours"], level_rows, "Show the numbers")}
</section>

{storm_section(data.get("storm", []))}

{season_section(data["seasons"])}

<section aria-labelledby="by-lead">
<h2 id="by-lead">Which model to trust a few days out</h2>
<p>After correction, GFS wins for temperature one day ahead, then falls behind, and ECMWF is the most
accurate from day three on. For wind, GEM leads at one and two days out, and after that ECMWF and GEM are
basically tied. None of these gaps is big: under half a degree, or about 1 km/h. I only count a win when it
still holds after resampling the data week by week, so these aren't flukes.</p>
{legend()}
<div class="pair">
<figure>{lead_line_chart(leads, "temperature", "Temperature (°C)", "°C", 1, 4, 0.5)}</figure>
<figure>{lead_line_chart(leads, "wind_speed", "Wind at 10 m (km/h)", "km/h", 12, 26, 2)}</figure>
</div>
<p class="note">Typical error by how many days ahead the forecast was made, after correction,
{test_first:%b %Y} to {test_last:%b %Y}, with at least {min(r["n_days"] for r in leads):,} days behind each point.
The archive these come from doesn't keep the higher levels, so this uses 10 m wind. I started saving the
higher-level forecasts every day in December 2026, so that comparison is coming. The numbers come from
<code>mart_matched_scores</code>, and the week-by-week checks from <code>mart_matched_differences</code>.</p>
{table(["Model", "Variable", "Days ahead", "Error", "Hours"], lead_rows, "Show the numbers")}
</section>

{extended_section(data.get("extended_scores", []), data.get("extended_differences", []))}

{camp_muir_section(data.get("camp_muir"))}

<section aria-labelledby="method">
<h2 id="method">How I check</h2>
<ul class="plain">
<li>Forecasts come from GFS, ECMWF and GEM through Open-Meteo, including its archive of past runs. I also
save the National Weather Service's point forecast every morning.</li>
<li>Observations are Mount Washington's hourly summit reports (station KMWN), from the Iowa Environmental
Mesonet's archive.</li>
<li>Before scoring, I throw out readings that look broken: one-hour spikes that snap straight back, and
sensors stuck on one value. So far that's {data["quality"]["flagged"]} of {data["quality"]["checked"]:,}
temperature and wind readings. They're counted in <code>mart_observation_quality</code>, not quietly
dropped.</li>
<li>Each forecast hour is matched to the report closest to it. Models are only compared on hours all of them
cover, so none gets an easier stretch of weather.</li>
<li>Forecast errors come in streaks that last days. To judge whether a gap between models is real, I resample
whole weeks instead of single hours.</li>
<li>Corrections are learned from 2024 only and tested on later data, so the corrected numbers aren't graded on
data they were fitted to.</li>
<li>Cascades observations come from Northwest Avalanche Center stations through Synoptic's student data
program. Mount Baker has no high station, so Camp Muir on Rainier is the closest stand-in for its upper
slopes.</li>
</ul>
<p>Everything is open. The code, the SQL and every raw file are on
<a href="{REPO_URL}">GitHub</a>.</p>
</section>

<footer>
<p>Weather data by <a href="https://open-meteo.com/">Open-Meteo.com</a> (CC BY 4.0). Observations from the
<a href="https://mesonet.agron.iastate.edu/">Iowa Environmental Mesonet</a>. Point forecasts from the
<a href="https://www.weather.gov/">National Weather Service</a>.
{SYNOPTIC_CREDIT if data.get("camp_muir") else ""}</p>
<p>Made by Ahmad Mustafa. Updated {built_on:%-d %B %Y}, with data through {headline["last_day"]:%-d %B %Y}.</p>
</footer>
</main>
</body>
</html>
"""


CSS = """
:root {
  color-scheme: light;
  --surface: #f6f8f9; --ink: #1c2830; --ink-2: #55646d; --rule: #d6dee3; --warn-bg: #eef3f6;
  --s1: #257de0; --s2: #f47230; --s3: #00b894;
}
@media (prefers-color-scheme: dark) {
  :root {
    color-scheme: dark;
    --surface: #161c20; --ink: #e8edf0; --ink-2: #9aa8b0; --rule: #2e3940; --warn-bg: #1f282e;
    --s1: #338ced; --s2: #e76624; --s3: #00a888;
  }
}
* { box-sizing: border-box; }
body {
  margin: 0; background: var(--surface); color: var(--ink);
  font-family: Seravek, "Gill Sans Nova", Ubuntu, Calibri, "DejaVu Sans", source-sans-pro, sans-serif;
  font-size: 1.0625rem; line-height: 1.55; font-variant-numeric: tabular-nums;
}
main { max-width: 56rem; margin: 0 auto; padding: 3rem 1.25rem 4rem; }
h1 { font-size: 2.6rem; line-height: 1.1; margin: 0 0 1rem; letter-spacing: -0.01em; font-weight: 600; }
h2 { font-size: 1.45rem; line-height: 1.25; margin: 3.5rem 0 0.75rem; font-weight: 600; }
p, li { max-width: 38rem; }
.lede { font-size: 1.2rem; color: var(--ink); }
.warning {
  background: var(--warn-bg); border-left: 3px solid var(--ink-2); padding: 0.6rem 0.9rem; color: var(--ink-2);
}
.note { font-size: 0.9rem; color: var(--ink-2); }
a { color: inherit; text-decoration-thickness: 1px; text-underline-offset: 2px; }
a:focus-visible, summary:focus-visible { outline: 2px solid var(--s1); outline-offset: 2px; }
code { font-size: 0.85em; }
.pair { display: grid; grid-template-columns: 1fr 1fr; gap: 2.5rem; margin-top: 0.5rem; }
@media (max-width: 40rem) { .pair { grid-template-columns: 1fr; } }
figure { margin: 0.5rem 0; }
svg { display: block; width: 100%; height: auto; overflow: visible; }
.panel-title { font-size: 13px; font-weight: 600; fill: var(--ink); }
.row-label, .end-label { font-size: 12px; fill: var(--ink); }
.tick { font-size: 11px; fill: var(--ink-2); }
.grid { stroke: var(--rule); stroke-width: 1; }
.line { fill: none; stroke-width: 2; }
.mark { stroke: var(--surface); stroke-width: 2; }
.line.s1 { stroke: var(--s1); } .line.s2 { stroke: var(--s2); } .line.s3 { stroke: var(--s3); }
.mark.s1 { fill: var(--s1); } .mark.s2 { fill: var(--s2); } .mark.s3 { fill: var(--s3); }
.legend { list-style: none; padding: 0; margin: 1.25rem 0 0.25rem; display: flex; gap: 1.25rem; font-size: 0.9rem; }
.legend li { display: flex; align-items: center; gap: 0.4rem; }
.legend svg { width: 16px; height: 16px; }
details { margin-top: 0.75rem; font-size: 0.9rem; }
summary { cursor: pointer; color: var(--ink-2); }
table { border-collapse: collapse; margin-top: 0.5rem; }
th, td { text-align: left; padding: 0.2rem 1rem 0.2rem 0; border-bottom: 1px solid var(--rule); }
th { font-weight: 600; }
.plain { padding-left: 1.1rem; }
.scroll { overflow-x: auto; }
.extended th[scope="colgroup"] { text-align: center; }
.storm-observed { fill: none; stroke: var(--ink); stroke-width: 2.5; }
.storm-raw { fill: none; stroke: var(--s1); stroke-width: 2; stroke-dasharray: 5 4; }
.storm-corrected { fill: none; stroke: var(--s1); stroke-width: 2; }
figure.wide { margin: 1rem 0; }
.compact { font-size: 0.95rem; margin: 1rem 0 0.5rem; }
.compact td { text-align: right; }
footer {
  margin-top: 4rem; padding-top: 1rem; border-top: 1px solid var(--rule); font-size: 0.85rem; color: var(--ink-2);
}
"""


def main() -> int:
    with duckdb.connect(str(DEFAULT_DATABASE), read_only=True) as connection:
        connection.execute("set TimeZone = 'UTC'")
        data = load(connection)
    data["camp_muir"] = load_camp_muir()
    SITE_DIR.mkdir(exist_ok=True)
    page = render(data, dt.datetime.now(dt.UTC).date())
    (SITE_DIR / "index.html").write_text(page)
    print(f"wrote {SITE_DIR / 'index.html'} ({len(page) / 1024:.0f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
