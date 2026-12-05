import json
import subprocess
import sys
from pathlib import Path

import pytest

from backend import rainfall

ROOT = Path(__file__).resolve().parent.parent
BODY = {"site_name": "Plot 14", "lat": 19.076, "lon": 72.878, "roof_area_m2": 100, "roof_type": "rcc",
        "open_space_m2": 40, "persons": 5, "lpcd": 120, "soil": "permeable", "purpose": "auto", "plot_area_m2": 600}


# ------------------------------------------------------------- rainfall
def test_nearest_city_lookup_mumbai():
    r = rainfall.from_table(19.1, 72.9)
    assert "Mumbai" in r["source"] and sum(r["monthly_mm"]) == pytest.approx(r["annual_mm"])


def test_far_location_has_no_offline_data():
    with pytest.raises(rainfall.RainfallUnavailable):
        rainfall.from_table(-33.9, 151.2)


def test_summarise_daily_series():
    times = ["2020-06-01", "2020-06-02", "2020-07-01", "2021-06-01", "2021-07-01"]
    vals = [10.0, 0.5, 100.0, 20.0, None]
    s = rainfall.summarise_daily(times, vals)
    assert s["annual_mm"] == pytest.approx((10 + 0.5 + 100 + 20) / 2)
    assert s["max_daily_mm"] == 100.0 and s["rain_days"] == 2 and s["monthly_mm"][5] == pytest.approx(15.25)


def test_online_source_used_when_enabled(monkeypatch):
    rainfall._cache.clear()
    monkeypatch.setenv("RTRWH_ONLINE", "1")
    monkeypatch.setattr(rainfall, "fetch_open_meteo", lambda lat, lon, years=20: {
        "annual_mm": 2000.0, "monthly_mm": [1] * 12, "rain_days": 70, "max_daily_mm": 300.0, "source": "mock"})
    assert rainfall.get_rainfall(19.0, 72.8)["source"] == "mock"
    rainfall._cache.clear()


def test_online_failure_falls_back_to_table(monkeypatch):
    rainfall._cache.clear()
    monkeypatch.setenv("RTRWH_ONLINE", "1")

    def boom(*a, **k):
        raise rainfall.RainfallUnavailable("offline")
    monkeypatch.setattr(rainfall, "fetch_open_meteo", boom)
    assert "Offline table" in rainfall.get_rainfall(19.0, 72.8)["source"]
    rainfall._cache.clear()


def test_manual_rainfall_without_location():
    r = rainfall.get_rainfall(None, None, 1200)
    assert r["annual_mm"] == 1200 and sum(r["monthly_mm"]) == pytest.approx(1200)


def test_override_keeps_location_shape():
    rainfall._cache.clear()
    r = rainfall.get_rainfall(19.076, 72.878, 1000)
    assert r["annual_mm"] == 1000 and sum(r["monthly_mm"]) == pytest.approx(1000)
    assert r["monthly_mm"][6] > r["monthly_mm"][0] * 50          # monsoon pattern kept


# ------------------------------------------------------------------ API
def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_selftest_endpoint(client):
    j = client.get("/api/selftest").json()
    assert j["pass"] is True and j["computed"]["gross_m3"] == 96.0


def test_rainfall_endpoint(client):
    assert client.get("/api/rainfall", params={"lat": 19.07, "lon": 72.87}).status_code == 200
    assert client.get("/api/rainfall", params={"lat": -33.9, "lon": 151.2}).status_code == 404


def test_assess_saves_and_returns(client):
    r = client.post("/api/assess", json=BODY)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["result"]["recharge"]["primary"] == "pit"
    assert any(n["level"] == "required" for n in j["result"]["regulation"])
    assert client.get(f"/api/assessments/{j['id']}").json()["site_name"] == "Plot 14"
    assert client.get("/api/assessments").json()[0]["id"] == j["id"]


def test_assess_with_manual_rainfall_only(client):
    r = client.post("/api/assess", json={"roof_area_m2": 100, "rainfall_annual_mm": 1200, "runoff_coefficient": 0.8, "persons": 5})
    assert r.status_code == 200
    assert r.json()["result"]["runoff"]["gross_m3_per_year"] == 96.0


@pytest.mark.parametrize("patch", [
    {"roof_area_m2": -5}, {"roof_area_m2": 0}, {"soil": "clay"}, {"lat": 120}, {"persons": -1},
    {"lat": None, "lon": None}, {"lon": None},
])
def test_assess_rejects_bad_input(client, patch):
    body = {**BODY, **patch}
    assert client.post("/api/assess", json=body).status_code == 422


def test_unknown_roof_type_is_422(client):
    assert client.post("/api/assess", json={**BODY, "roof_type": "glass"}).status_code == 422


def test_missing_assessment_404(client):
    assert client.get("/api/assessments/999").status_code == 404
    assert client.get("/report/999").status_code == 404


def test_report_escapes_site_name(client):
    j = client.post("/api/assess", json={**BODY, "site_name": "<script>alert(1)</script>"}).json()
    html = client.get(f"/report/{j['id']}").text
    assert "<script>alert(1)</script>" not in html and "&lt;script&gt;" in html
    assert "Recommendation" in html


def test_frontend_is_served(client):
    r = client.get("/")
    assert r.status_code == 200 and "Rooftop rainwater harvesting" in r.text


# ---------------------------------------------- manual comparison (H1)
def test_manual_sample_sites_within_tolerance():
    out = subprocess.run([sys.executable, str(ROOT / "scripts" / "validate_manual.py"), "--tolerance", "0.5"],
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "ALL WITHIN TOLERANCE" in out.stdout
