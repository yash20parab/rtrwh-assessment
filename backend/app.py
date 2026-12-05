"""FastAPI backend for the on-spot RTRWH / artificial recharge assessment app.

Run:  python -m uvicorn backend.app:app --reload --port 8002
"""
from __future__ import annotations

from pathlib import Path
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import db, engine, rainfall, report

app = FastAPI(title="RTRWH & Artificial Recharge Assessment", version="0.1.0")
FRONTEND = Path(__file__).parent.parent / "frontend"


class AssessRequest(BaseModel):
    site_name: str = Field("", max_length=120)
    lat: Optional[float] = Field(None, ge=-90, le=90)
    lon: Optional[float] = Field(None, ge=-180, le=180)
    roof_area_m2: float = Field(..., gt=0, le=1_000_000)
    roof_type: str = "rcc"
    runoff_coefficient: Optional[float] = Field(None, gt=0, le=1)
    open_space_m2: float = Field(0, ge=0, le=1_000_000)
    persons: int = Field(0, ge=0, le=100_000)
    lpcd: float = Field(120, ge=0, le=2000)
    soil: Literal["permeable", "impervious_top", "hard_rock"] = "permeable"
    depth_to_permeable_m: Optional[float] = Field(None, ge=0, le=500)
    water_level_m: Optional[float] = Field(None, ge=0, le=500)
    existing_well: Literal["none", "dugwell", "tubewell"] = "none"
    purpose: Literal["auto", "recharge", "storage", "both"] = "auto"
    plot_area_m2: Optional[float] = Field(None, gt=0, le=10_000_000)
    rainfall_annual_mm: Optional[float] = Field(None, gt=0, lt=12000)
    rainfall_profile: str = "deccan_monsoon"
    design_intensity_mm_hr: Optional[float] = Field(None, gt=0, le=300)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "rules_version": engine.load_rules()["version"]}


@app.get("/api/rules")
def rules() -> dict:
    r = engine.load_rules()
    return {"rules": r, "roof_types": {k: v["label"] for k, v in r["runoff_coefficients"]["roof_types"].items()},
            "soils": engine.SOILS}


@app.get("/api/rainfall")
def rainfall_lookup(lat: float = Query(..., ge=-90, le=90), lon: float = Query(..., ge=-180, le=180)) -> dict:
    try:
        return rainfall.get_rainfall(lat, lon)
    except rainfall.RainfallUnavailable as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.get("/api/selftest")
def selftest() -> dict:
    """Reproduces the published worked example (testing slide: formula checks)."""
    return engine.reference_case()


@app.post("/api/assess")
def assess(req: AssessRequest) -> dict:
    if req.lat is None and req.lon is None and req.rainfall_annual_mm is None:
        raise HTTPException(422, "Give a location (GPS or map) or type in the annual rainfall.")
    if (req.lat is None) != (req.lon is None):
        raise HTTPException(422, "Give both latitude and longitude.")
    try:
        rain = rainfall.get_rainfall(req.lat, req.lon, req.rainfall_annual_mm, req.rainfall_profile)
    except rainfall.RainfallUnavailable as exc:
        raise HTTPException(422, str(exc))
    site = engine.SiteInput(
        roof_area_m2=req.roof_area_m2, rainfall=rain, roof_type=req.roof_type,
        runoff_coefficient=req.runoff_coefficient, open_space_m2=req.open_space_m2, persons=req.persons,
        lpcd=req.lpcd, soil=req.soil, depth_to_permeable_m=req.depth_to_permeable_m,
        water_level_m=req.water_level_m, existing_well=req.existing_well, purpose=req.purpose,
        plot_area_m2=req.plot_area_m2, lat=req.lat, lon=req.lon, design_intensity_mm_hr=req.design_intensity_mm_hr,
    )
    try:
        result = engine.assess(site)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    new_id = db.save(req.site_name, req.model_dump(), result)
    return {"id": new_id, "site_name": req.site_name, "result": result}


@app.get("/api/assessments")
def assessments(limit: int = Query(50, ge=1, le=200)) -> list[dict]:
    return db.list_recent(limit)


@app.get("/api/assessments/{assessment_id}")
def assessment(assessment_id: int) -> dict:
    rec = db.get(assessment_id)
    if rec is None:
        raise HTTPException(404, "Assessment not found")
    return rec


@app.get("/report/{assessment_id}", response_class=HTMLResponse)
def report_page(assessment_id: int) -> str:
    rec = db.get(assessment_id)
    if rec is None:
        raise HTTPException(404, "Assessment not found")
    return report.render_report(rec)


if FRONTEND.exists():
    app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
