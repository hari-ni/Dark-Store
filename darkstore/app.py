"""Web app for the dark store site selector."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from darkstore.config import ROOT, load_assumptions
from darkstore.engine import (
    StudyArea,
    apply_assumption_overrides,
    baseline_coverage,
    evaluate_site,
    locality_bbox,
    new_city_summary,
    prepare_new_city,
    search_best_sites,
)
from darkstore.osm_prepare import DATA_DIR

WEB_DIR = ROOT / "web"
app = FastAPI(title="Dark store site selector")
STATE: dict[str, Any] = {"area": None, "mode": "bengaluru"}


class EvaluateRequest(BaseModel):
    lat: float
    lon: float
    assumptions: dict[str, Any] | None = None
    ride_minutes: float | None = None
    lease_rent_inr_per_sqft_month: float | None = None


class SearchRequest(BaseModel):
    assumptions: dict[str, Any] | None = None
    bbox: dict[str, Any] | None = None


def _numeric_bbox(raw: dict[str, Any] | None) -> dict[str, float]:
    if not raw:
        raise HTTPException(
            status_code=400,
            detail="Choose a region by searching a locality or drawing a rectangle.",
        )
    try:
        return {
            "south": float(raw["south"]),
            "west": float(raw["west"]),
            "north": float(raw["north"]),
            "east": float(raw["east"]),
        }
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=400,
            detail="Region must include numeric south, west, north, and east bounds.",
        ) from exc


class CoverageRequest(BaseModel):
    assumptions: dict[str, Any] | None = None


class LocalityRequest(BaseModel):
    query: str = Field(min_length=1)


class NewCityRequest(BaseModel):
    city: str = Field(min_length=1)
    assumptions: dict[str, Any] | None = None


def get_area() -> StudyArea:
    if STATE["area"] is None:
        if not (DATA_DIR / "graph.json").exists():
            raise HTTPException(
                status_code=503,
                detail="Prepared OSM data is missing. Run python prepare_osm.py first.",
            )
        STATE["area"] = StudyArea()
    return STATE["area"]


@app.on_event("startup")
def startup() -> None:
    if (DATA_DIR / "graph.json").exists():
        STATE["area"] = StudyArea()
        STATE["mode"] = "bengaluru"


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/assumptions")
def assumptions() -> dict[str, Any]:
    return load_assumptions()


@app.get("/api/map")
def map_payload() -> dict[str, Any]:
    area = get_area()
    payload = area.public_map_payload()
    payload["mode"] = STATE["mode"]
    return payload


@app.post("/api/evaluate")
def evaluate(request: EvaluateRequest) -> dict[str, Any]:
    area = get_area()
    apply_assumption_overrides(area, request.assumptions)
    ride = request.ride_minutes
    if STATE["mode"] == "new_city" and ride is None:
        ride = float(area.assumptions["new_city"]["ride_minutes"])
    existing = STATE["mode"] != "new_city"
    return evaluate_site(
        area,
        request.lat,
        request.lon,
        ride_minutes=ride,
        lease_rent_per_sqft=request.lease_rent_inr_per_sqft_month,
        existing_stores=existing,
    )


@app.post("/api/coverage")
def coverage(request: CoverageRequest) -> dict[str, Any]:
    area = get_area()
    apply_assumption_overrides(area, request.assumptions)
    ride = None
    existing = STATE["mode"] != "new_city"
    if STATE["mode"] == "new_city":
        ride = float(area.assumptions["new_city"]["ride_minutes"])
    return baseline_coverage(area, ride_minutes=ride, existing_stores=existing)


@app.post("/api/locality")
def locality(request: LocalityRequest) -> dict[str, Any]:
    area = get_area()
    try:
        return locality_bbox(request.query, area)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/search")
def search(request: SearchRequest) -> dict[str, Any]:
    area = get_area()
    apply_assumption_overrides(area, request.assumptions)
    ride = None
    if STATE["mode"] == "new_city":
        ride = float(area.assumptions["new_city"]["ride_minutes"])
    return search_best_sites(area, ride_minutes=ride, bbox=_numeric_bbox(request.bbox))


@app.post("/api/new-city")
def new_city(request: NewCityRequest) -> dict[str, Any]:
    try:
        area = prepare_new_city(request.city, load_assumptions())
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    apply_assumption_overrides(area, request.assumptions)
    STATE["area"] = area
    STATE["mode"] = "new_city"
    summary = new_city_summary(area)
    summary["map"] = area.public_map_payload()
    return summary


@app.post("/api/reset-bengaluru")
def reset_bengaluru() -> dict[str, str]:
    STATE["area"] = StudyArea()
    STATE["mode"] = "bengaluru"
    return {"status": "reset"}


@app.get("/")
def index() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


if WEB_DIR.exists():
    app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")
