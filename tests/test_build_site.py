"""Tests for the results page: it must stay a static page with nothing loaded
from elsewhere, and it must carry the attribution the data licenses require."""

import datetime as dt
import re

from pipeline.build_site import render

FIRST, LAST = dt.date(2025, 1, 1), dt.date(2026, 11, 30)


def fake_data():
    levels = []
    for comparison in ("levels", "corrected_levels"):
        for model in ("gfs_seamless", "ecmwf_ifs025", "gem_seamless"):
            for level, mae in (("surface", 40.0), ("850hPa", 20.0), ("800hPa", 15.0), ("700hPa", 16.0)):
                levels.append(
                    {"comparison": comparison, "model": model, "level": level, "mae": mae,
                     "n_hours": 1000, "first_day": FIRST, "last_day": LAST}
                )  # fmt: skip
    leads = [
        {"variable": variable, "lead_days": lead, "model": model, "mae": 2.0 + lead / 10,
         "n_hours": 500, "n_days": 400, "first_day": FIRST, "last_day": LAST}
        for variable in ("temperature", "wind_speed")
        for model in ("gfs_seamless", "ecmwf_ifs025", "gem_seamless")
        for lead in range(1, 8)
    ]  # fmt: skip
    headline = {"worst_bias": -51.2, "best_bias": -35.6, "first_day": FIRST, "last_day": LAST, "min_days": 1000}
    quality = {"flagged": 3, "checked": 51302}
    seasons = [
        {"season": season, "candidate": candidate, "mae": mae, "n_days": 200}
        for season in ("winter", "spring", "summer", "autumn")
        for candidate, mae in (("surface", 50.0), ("800hPa/linear", 12.0))
    ]
    issued = dt.datetime(2026, 12, 21, 12, tzinfo=dt.UTC)
    outlook = [
        {"day": dt.date(2026, 12, 22) + dt.timedelta(days=d), "model": m, "variable": v, "issued_at": issued,
         "value": value, "typical_error": err, "n_hours": 12}
        for d in range(7)
        for m in ("gfs_seamless", "ecmwf_ifs025", "gem_seamless")
        for v, value, err in (("wind_speed", 70.0, 20.0), ("temperature", -8.0, 3.0))
    ]  # fmt: skip
    return {
        "outlook": outlook,
        "headline": headline,
        "observed_wind": 56.5,
        "quality": quality,
        "seasons": seasons,
        "levels": levels,
        "leads": leads,
    }


PAGE = render(fake_data(), dt.date(2026, 12, 21))


def test_page_runs_no_scripts_and_loads_nothing_from_elsewhere():
    # No script means no API calls and no keys; no src/href to other sites
    # except plain links means nothing is fetched when the page opens.
    assert "<script" not in PAGE.lower()
    assert not re.search(r"""\s(src|srcset)=""", PAGE)
    assert "@import" not in PAGE and "url(" not in PAGE


def test_page_carries_required_attribution():
    assert 'Weather data by <a href="https://open-meteo.com/">Open-Meteo.com</a>' in PAGE
    assert "Iowa Environmental Mesonet" in PAGE


def test_page_shows_the_safety_warning():
    assert "not whether it's safe to go" in PAGE


def test_numbers_reach_the_page():
    assert "36 to 51 km/h" in PAGE
    # A missing value would print as None in a table cell or tooltip.
    assert "<td>None" not in PAGE and ": None" not in PAGE and "nan" not in PAGE.lower()


def test_camp_muir_section_credits_synoptic_and_is_skipped_without_published_files():
    from pipeline.build_site import SYNOPTIC_CREDIT, camp_muir_section

    assert camp_muir_section(None) == ""
    heights = [
        {"model": m, "level": lv, "variable": "temperature", "n_hours": 8000, "n_days": 340,
         "first_day": "2025-12-22", "last_day": "2026-11-30", "bias": b, "mae": e}
        for m in ("gfs_seamless", "ecmwf_ifs025", "gem_seamless")
        for lv, b, e in (("surface", -3.5, 3.8), ("700hPa", 0.1, 1.5))
    ]  # fmt: skip
    leads = [
        {"model": m, "variable": "wind_speed", "lead_days": d, "n_hours": 5000, "n_days": 250,
         "first_day": "2026-01-13", "last_day": "2026-11-30", "bias": -18.0, "mae": 20.0}
        for m in ("gfs_seamless", "ecmwf_ifs025", "gem_seamless")
        for d in range(1, 8)
    ]  # fmt: skip
    quality = [
        {"variable": "wind_speed", "flag": "ok", "n_hours": 63},
        {"variable": "wind_speed", "flag": "stuck", "n_hours": 37},
    ]
    section = camp_muir_section({"heights": heights, "leads": leads, "quality": quality})
    assert SYNOPTIC_CREDIT in section and "37% of hours" in section


def test_outlook_shows_ranges_and_is_skipped_when_empty():
    from pipeline.build_site import outlook_section

    assert outlook_section([]) == ""
    assert "50 to 90 km/h" in PAGE and "The next 7 days on Mount Washington" in PAGE


def test_storm_section_reports_measured_forecast_and_corrected():
    from pipeline.build_site import storm_section

    assert storm_section([]) == ""
    start = dt.datetime(2025, 2, 17, tzinfo=dt.UTC)
    rows = []
    for hour in range(48):
        at = start + dt.timedelta(hours=hour)
        rows += [
            {"valid_at": at, "correction": "raw", "corrected_value": 40.0, "observed_value": 150.0},
            {"valid_at": at, "correction": "seasonal_linear", "corrected_value": 100.0, "observed_value": 150.0},
        ]
    section = storm_section(rows)
    assert "averaged 150 km/h" in section and "said 40 km/h" in section and "said 100" in section
    assert "noon" in section and "midnight" in section


def test_extended_section_bolds_only_a_clear_winner():
    from pipeline.build_site import extended_section

    models = ["gfs_seamless", "ecmwf_ifs025", "gem_seamless", "icon_seamless"]
    scores = [
        {"model": m, "variable": v, "lead_days": lead, "mae": 1.0 + i, "n_hours": 5000,
         "first_day": dt.date(2025, 3, 1), "last_day": dt.date(2026, 11, 30)}
        for i, m in enumerate(models)
        for v in ("temperature", "wind_speed")
        for lead in (1, 4)
    ]  # fmt: skip
    assert extended_section([s for s in scores if s["model"] != "icon_seamless"], []) == ""
    # GFS is best everywhere; clearly ahead of ECMWF only for temperature 1 day ahead.
    differences = [{"variable": "temperature", "lead_days": 1, "candidate_a": "ecmwf_ifs025",
                    "candidate_b": "gfs_seamless", "better": "gfs_seamless"}]  # fmt: skip
    section = extended_section(scores, differences)
    assert section.count("<strong>") == 1 and section.count("1.0*") == 1 and "4 models, one summit" in section
