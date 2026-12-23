"""Site evaluation, search, and new-city scoring on prepared map data."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from darkstore.calc import (
    counted_overlap,
    gap_orders,
    monthly_lease_rent,
    neighbor_pushed_below_break_even,
    rank_passing_sites,
    score_from_condition_orders,
)
from darkstore.config import ROOT, load_assumptions, merge_assumptions, ride_budget_minutes
from darkstore.coverage import (
    CONDITIONS,
    build_condition_graph,
    covered_cells,
    reachable_nodes,
    snap_node,
)
from darkstore.osm_prepare import DATA_DIR, prepare_study_area

WEB_DIR = ROOT / "web"


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


class StudyArea:
    def __init__(self, data_dir: Path | None = None, assumptions: dict[str, Any] | None = None):
        self.data_dir = data_dir or DATA_DIR
        self.assumptions = assumptions or load_assumptions()
        self.reload()

    def reload(self) -> None:
        required = ["graph.json", "grid.json", "placeholders.json", "meta.json"]
        if not all((self.data_dir / name).exists() for name in required):
            prepare_study_area(self.assumptions, output_dir=self.data_dir)
        self.graph = _read_json(self.data_dir / "graph.json")
        self.grid = _read_json(self.data_dir / "grid.json")
        self.placeholders = _read_json(self.data_dir / "placeholders.json")
        self.meta = _read_json(self.data_dir / "meta.json")
        self.cells_by_id = {cell["id"]: cell for cell in self.grid["cells"]}
        self.condition_graphs = {
            condition: build_condition_graph(
                self.graph, self.placeholders, self.assumptions, condition
            )
            for condition in CONDITIONS
        }
        self._existing_cache: dict[float, dict[str, Any]] = {}

    def public_map_payload(self) -> dict[str, Any]:
        return {
            "meta": self.meta,
            "assumptions": self.assumptions,
            "placeholders": self.placeholders,
            "grid": {
                "label": self.grid["label"],
                "cell_size_m": self.grid["cell_size_m"],
                "cells": [
                    {
                        "id": cell["id"],
                        "lat": cell["lat"],
                        "lon": cell["lon"],
                        "bounds": cell["bounds"],
                        "cell_type": cell["cell_type"],
                        "market_demand": cell["market_demand"],
                        "zone": cell["zone"],
                    }
                    for cell in self.grid["cells"]
                ],
            },
            "water_rings": self.graph.get("water_rings", []),
            "attribution": "© OpenStreetMap contributors",
            "baseline_coverage": baseline_coverage(self),
        }


def _coverage_for_point(
    area: StudyArea,
    lat: float,
    lon: float,
    ride_minutes: float,
) -> dict[str, Any]:
    node_id = snap_node(area.graph, lat, lon)
    by_condition = {}
    for condition in CONDITIONS:
        reachable = reachable_nodes(area.condition_graphs[condition], node_id, ride_minutes)
        cells = covered_cells(area.grid, reachable)
        by_condition[condition] = {
            "node_id": node_id,
            "cell_ids": [cell["id"] for cell in cells],
            "cells": cells,
        }
    return {"node_id": node_id, "by_condition": by_condition}


def baseline_coverage(
    area: StudyArea,
    ride_minutes: float | None = None,
    existing_stores: bool = True,
) -> dict[str, Any]:
    ride = ride_budget_minutes(area.assumptions) if ride_minutes is None else ride_minutes
    if not existing_stores:
        empty = {condition: [] for condition in CONDITIONS}
        return {"ride_minutes": ride, "existing_cell_ids": empty}
    existing = _existing_coverage(area, ride)
    return {
        "ride_minutes": ride,
        "existing_cell_ids": {
            condition: sorted(existing["union"][condition]) for condition in CONDITIONS
        },
    }


def _existing_coverage(area: StudyArea, ride_minutes: float) -> dict[str, dict[str, Any]]:
    cached = area._existing_cache.get(ride_minutes)
    if cached is not None:
        return cached
    store_cover = {}
    union = {condition: set() for condition in CONDITIONS}
    for store in area.placeholders.get("existing_stores", []):
        coverage = _coverage_for_point(area, store["lat"], store["lon"], ride_minutes)
        store_cover[store["id"]] = coverage
        for condition in CONDITIONS:
            union[condition].update(coverage["by_condition"][condition]["cell_ids"])
    result = {"stores": store_cover, "union": union}
    area._existing_cache[ride_minutes] = result
    return result


def _orders_in_cells(area: StudyArea, cell_ids: set[str]) -> float:
    capture = float(area.assumptions["capture_share"])
    total = 0.0
    for cell_id in cell_ids:
        cell = area.cells_by_id[cell_id]
        total += gap_orders(cell["market_demand"], capture)
    return total


def _store_break_even(area: StudyArea, store: dict[str, Any]) -> dict[str, Any]:
    mix = area.assumptions["routing"]["default_customer_mix"]
    return score_from_condition_orders(
        gap_by_condition={condition: 0.0 for condition in CONDITIONS},
        overlap_by_condition={condition: 0.0 for condition in CONDITIONS},
        rescue_by_condition={condition: 0.0 for condition in CONDITIONS},
        mix=mix,
        lease_rent_per_sqft=float(store["lease_rent_inr_per_sqft_month"]),
        assumptions=area.assumptions,
    )


def evaluate_site(
    area: StudyArea,
    lat: float,
    lon: float,
    *,
    ride_minutes: float | None = None,
    mix: dict[str, float] | None = None,
    lease_rent_per_sqft: float | None = None,
    existing_stores: bool = True,
) -> dict[str, Any]:
    assumptions = area.assumptions
    ride = ride_budget_minutes(assumptions) if ride_minutes is None else ride_minutes
    mix = mix or assumptions["routing"]["default_customer_mix"]
    new_coverage = _coverage_for_point(area, lat, lon, ride)
    existing = _existing_coverage(area, ride) if existing_stores else {
        "stores": {},
        "union": {condition: set() for condition in CONDITIONS},
    }
    capture = float(assumptions["capture_share"])
    overlap_share = float(assumptions["overlap_share_for_new_store"])

    gap_by_condition = {}
    overlap_by_condition = {}
    rescue_by_condition = {}
    geography = {}

    normal_existing = existing["union"]["normal"]
    for condition in CONDITIONS:
        new_ids = set(new_coverage["by_condition"][condition]["cell_ids"])
        existing_ids = existing["union"][condition]
        overlap_ids = new_ids & existing_ids
        newly_covered_ids = new_ids - existing_ids
        gap_ids = {cell_id for cell_id in new_ids if cell_id not in normal_existing}
        rescue_ids = set()
        if condition != "normal":
            lost_ids = normal_existing - existing_ids
            rescue_ids = new_ids & lost_ids
            gap_ids -= rescue_ids
        gap_demand = sum(area.cells_by_id[cell_id]["market_demand"] for cell_id in gap_ids)
        rescue_demand = sum(area.cells_by_id[cell_id]["market_demand"] for cell_id in rescue_ids)
        gap_by_condition[condition] = gap_orders(gap_demand, capture)
        overlap_by_condition[condition] = _orders_in_cells(area, overlap_ids)
        rescue_by_condition[condition] = gap_orders(rescue_demand, capture)
        geography[condition] = {
            "covered_cell_ids": sorted(new_ids),
            "overlap_cell_ids": sorted(overlap_ids),
            "newly_covered_cell_ids": sorted(newly_covered_ids),
            "gap_cell_ids": sorted(gap_ids),
            "rescue_cell_ids": sorted(rescue_ids),
            "existing_cell_ids": sorted(existing_ids),
            "covered_cells": len(new_ids),
            "overlap_cells": len(overlap_ids),
            "newly_covered_cells": len(newly_covered_ids),
        }

    nearest_cell = min(
        area.grid["cells"],
        key=lambda cell: (cell["lat"] - lat) ** 2 + (cell["lon"] - lon) ** 2,
    )
    rent = (
        float(nearest_cell["lease_rent_inr_per_sqft_month"])
        if lease_rent_per_sqft is None
        else float(lease_rent_per_sqft)
    )
    score = score_from_condition_orders(
        gap_by_condition=gap_by_condition,
        overlap_by_condition=overlap_by_condition,
        rescue_by_condition=rescue_by_condition,
        mix=mix,
        lease_rent_per_sqft=rent,
        assumptions=assumptions,
    )

    neighbor_flags = []
    for store in area.placeholders.get("existing_stores", []) if existing_stores else []:
        store_score = _store_break_even(area, store)
        store_normal_ids = set(existing["stores"][store["id"]]["by_condition"]["normal"]["cell_ids"])
        store_volume = _orders_in_cells(area, store_normal_ids)
        moved = 0.0
        for condition in CONDITIONS:
            overlap_ids = set(geography[condition]["overlap_cell_ids"]) & store_normal_ids
            moved += float(assumptions["condition_weights"][condition]) * counted_overlap(
                _orders_in_cells(area, overlap_ids), overlap_share
            )
        flagged = neighbor_pushed_below_break_even(
            store_volume, moved, store_score["break_even_orders_per_day"]
        )
        neighbor_flags.append(
            {
                "store_id": store["id"],
                "name": store["name"],
                "current_orders": store_volume,
                "break_even_orders_per_day": store_score["break_even_orders_per_day"],
                "orders_moved_weighted": moved,
                "flagged": flagged,
                "capacity_note": "PLACEHOLDER: store capacity is not in the PRD; neighbor load is current placeholder orders.",
            }
        )

    floor_ok = geography["normal"]["covered_cells"] > 0
    return {
        "lat": lat,
        "lon": lon,
        "ride_minutes": ride,
        "six_minute_floor_passes": floor_ok,
        "lease_rent_inr_per_sqft_month": rent,
        "zone": nearest_cell["zone"],
        "customer_mix": mix,
        "geography": geography,
        "score": score,
        "neighbor_flags": neighbor_flags,
        "assumptions_used": {
            "capture_share": assumptions["capture_share"],
            "overlap_share_for_new_store": assumptions["overlap_share_for_new_store"],
            "condition_weights": assumptions["condition_weights"],
            "maintenance_inr_per_month": assumptions["maintenance_inr_per_month"],
            "target_profit_inr_per_month": assumptions["target_profit_inr_per_month"],
            "days_per_month": assumptions["days_per_month"],
            "store_size_sqft": assumptions["store_size_sqft"],
            "gross_margin": assumptions["gross_margin"],
            "customer_fee_per_order_inr": assumptions["customer_fee_per_order_inr"],
            "delivery_and_packing_cost_per_order_inr": assumptions["delivery_and_packing_cost_per_order_inr"],
            "basket_value_inr": assumptions["basket_value_inr"],
            "customer_mix": mix,
            "ride_minutes": ride,
            "placeholder_label": assumptions["label"],
            "routing_label": assumptions["routing"]["label"],
        },
        "localities_note": "Newly covered cells are shown as filled gaps. Locality names are not in the placeholder grid.",
    }


def _approach_a_score(evaluation: dict[str, Any], overlap_share: float) -> float:
    geo = evaluation["geography"]["normal"]
    return geo["newly_covered_cells"] + overlap_share * geo["overlap_cells"]


def _plot_in_bbox(plot: dict[str, Any], bbox: dict[str, float] | None) -> bool:
    if not bbox:
        return True
    return (
        float(bbox["south"]) <= float(plot["lat"]) <= float(bbox["north"])
        and float(bbox["west"]) <= float(plot["lon"]) <= float(bbox["east"])
    )


def search_best_sites(
    area: StudyArea,
    ride_minutes: float | None = None,
    bbox: dict[str, float] | None = None,
) -> dict[str, Any]:
    assumptions = area.assumptions
    ride = ride_budget_minutes(assumptions) if ride_minutes is None else ride_minutes
    overlap_share = float(assumptions["overlap_share_for_new_store"])
    evaluations = []
    plots = [plot for plot in area.placeholders.get("empty_plots", []) if _plot_in_bbox(plot, bbox)]
    for plot in plots:
        evaluation = evaluate_site(
            area,
            plot["lat"],
            plot["lon"],
            ride_minutes=ride,
            lease_rent_per_sqft=plot["lease_rent_inr_per_sqft_month"],
        )
        evaluation["plot_id"] = plot["id"]
        evaluation["plot_name"] = plot["name"]
        if evaluation["six_minute_floor_passes"]:
            evaluations.append(evaluation)

    approach_a = sorted(
        evaluations,
        key=lambda item: _approach_a_score(item, overlap_share),
        reverse=True,
    )[:3]
    approach_b = sorted(
        evaluations,
        key=lambda item: item["score"]["affordable_lease_rent"] - item["score"]["monthly_lease_rent"],
        reverse=True,
    )[:3]
    candidates = []
    seen = set()
    for item in approach_a + approach_b:
        if item["plot_id"] in seen:
            continue
        seen.add(item["plot_id"])
        item = dict(item)
        item["found_by"] = []
        if item["plot_id"] in {site["plot_id"] for site in approach_a}:
            item["found_by"].append("Most coverage")
        if item["plot_id"] in {site["plot_id"] for site in approach_b}:
            item["found_by"].append("Lease rent")
        candidates.append(item)

    passing_for_rank = []
    for item in candidates:
        packed = dict(item["score"])
        packed["plot_id"] = item["plot_id"]
        packed["passes_decision_rules"] = item["score"]["passes_decision_rules"]
        passing_for_rank.append(packed)
    ranked = rank_passing_sites(passing_for_rank)
    recommendation = None
    if ranked:
        winner_id = ranked[0]["plot_id"]
        recommendation = next(item for item in candidates if item["plot_id"] == winner_id)
        profit = recommendation["score"]["weighted"]["monthly_profit"]
        target = float(assumptions["target_profit_inr_per_month"])
        recommendation = {
            "plot_id": winner_id,
            "plot_name": recommendation["plot_name"],
            "reason": (
                "Highest weighted monthly profit among sites that pass viability and network checks, "
                "then coverage retention, then lease rent per network order."
            ),
            "engagement_note": (
                "PRD engagement tradeoff has no numeric threshold. "
                f"Weighted monthly profit is {profit:.0f} INR versus target profit {target:.0f} INR."
            ),
        }
    return {
        "approach_a": [
            {"plot_id": item["plot_id"], "plot_name": item["plot_name"], "score": _approach_a_score(item, overlap_share)}
            for item in approach_a
        ],
        "approach_b": [
            {
                "plot_id": item["plot_id"],
                "plot_name": item["plot_name"],
                "affordable_minus_asking": item["score"]["affordable_lease_rent"]
                - item["score"]["monthly_lease_rent"],
            }
            for item in approach_b
        ],
        "candidates": candidates,
        "ranked_passing": ranked,
        "recommendation": recommendation,
        "ride_minutes": ride,
        "placeholder_label": area.placeholders["label"],
        "region_bbox": bbox,
        "plots_in_region": len(plots),
        "empty_message": (
            None
            if plots
            else "No placeholder empty plots fall inside the selected region."
        ),
    }


def new_city_summary(area: StudyArea) -> dict[str, Any]:
    ride = float(area.assumptions["new_city"]["ride_minutes"])
    plots = area.placeholders.get("empty_plots") or []
    evaluations = [
        evaluate_site(
            area,
            plot["lat"],
            plot["lon"],
            ride_minutes=ride,
            lease_rent_per_sqft=plot["lease_rent_inr_per_sqft_month"],
            existing_stores=False,
        )
        for plot in plots
    ]
    demand = sum(cell["market_demand"] for cell in area.grid["cells"])
    best = None
    if evaluations:
        best = max(evaluations, key=lambda item: item["geography"]["normal"]["covered_cells"])
    return {
        "label": area.assumptions["new_city"]["label"],
        "city": area.meta.get("city"),
        "ride_minutes": ride,
        "market_demand": demand,
        "placeholder_demand_label": area.grid["label"],
        "candidate_count": len(evaluations),
        "best_coverage_site": best,
        "fixed_costs": None if best is None else best["score"]["fixed_costs"],
        "covered_cells": None if best is None else best["geography"]["normal"]["covered_cells"],
        "open_points": [
            "Demand estimation for a new city is an open point; placeholder grid rates are used.",
            "How loose coverage may be is an open point; ride minutes come from config.",
        ],
    }


def apply_assumption_overrides(area: StudyArea, overrides: dict[str, Any] | None) -> StudyArea:
    area.assumptions = merge_assumptions(load_assumptions(), overrides or {})
    area.condition_graphs = {
        condition: build_condition_graph(area.graph, area.placeholders, area.assumptions, condition)
        for condition in CONDITIONS
    }
    area._existing_cache = {}
    return area


def geocode_city(name: str) -> dict[str, Any] | None:
    import requests

    response = requests.get(
        "https://nominatim.openstreetmap.org/search",
        params={"q": name, "format": "json", "limit": 1, "addressdetails": 0},
        headers={"User-Agent": "DarkStoreSiteSelector/0.1"},
        timeout=30,
    )
    response.raise_for_status()
    results = response.json()
    if not results:
        return None
    hit = results[0]
    location: dict[str, Any] = {
        "lat": float(hit["lat"]),
        "lon": float(hit["lon"]),
        "display_name": hit.get("display_name", name),
    }
    raw_bbox = hit.get("boundingbox")
    if raw_bbox and len(raw_bbox) == 4:
        location["bbox"] = {
            "south": float(raw_bbox[0]),
            "north": float(raw_bbox[1]),
            "west": float(raw_bbox[2]),
            "east": float(raw_bbox[3]),
        }
    return location


def locality_bbox(query: str, area: StudyArea) -> dict[str, Any]:
    city = area.meta.get("city") or area.assumptions["study_area"]["city"]
    location = geocode_city(f"{query}, {city}")
    if not location:
        raise ValueError(f"Could not find locality: {query}")
    bbox = location.get("bbox")
    if not bbox:
        span = float(area.assumptions["new_city"]["half_span_deg"])
        bbox = {
            "south": location["lat"] - span,
            "west": location["lon"] - span,
            "north": location["lat"] + span,
            "east": location["lon"] + span,
        }
    study = area.meta.get("bbox") or area.assumptions["study_area"]["bbox"]
    clipped = {
        "south": max(float(bbox["south"]), float(study["south"])),
        "west": max(float(bbox["west"]), float(study["west"])),
        "north": min(float(bbox["north"]), float(study["north"])),
        "east": min(float(bbox["east"]), float(study["east"])),
    }
    if clipped["south"] >= clipped["north"] or clipped["west"] >= clipped["east"]:
        raise ValueError(f"{query} is outside the current study area.")
    return {
        "query": query,
        "display_name": location["display_name"],
        "lat": location["lat"],
        "lon": location["lon"],
        "bbox": clipped,
    }


def prepare_new_city(city: str, assumptions: dict[str, Any] | None = None) -> StudyArea:
    assumptions = assumptions or load_assumptions()
    location = geocode_city(city)
    if not location:
        raise ValueError(f"Could not geocode city: {city}")
    span = float(assumptions["new_city"]["half_span_deg"])
    bbox = {
        "south": location["lat"] - span,
        "west": location["lon"] - span,
        "north": location["lat"] + span,
        "east": location["lon"] + span,
    }
    output_dir = DATA_DIR / "new_city"
    if output_dir.exists():
        for path in output_dir.glob("*"):
            path.unlink()
    prepare_study_area(assumptions, bbox=bbox, city=city, output_dir=output_dir)
    area = StudyArea(data_dir=output_dir, assumptions=assumptions)
    area.placeholders["existing_stores"] = []
    area.meta["study_area_label"] = (
        f"PLACEHOLDER new-city extent around {city}; demand and plots are illustrative."
    )
    return area
