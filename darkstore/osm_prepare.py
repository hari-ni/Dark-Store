"""Prepare OpenStreetMap road data and a labeled placeholder demand grid."""

from __future__ import annotations

import json
import math
import time
from pathlib import Path
from typing import Any

import requests

from darkstore.calc import cell_market_demand
from darkstore.config import ROOT, load_assumptions
from darkstore.geo import haversine_m, point_in_ring, to_utm, to_wgs84

DATA_DIR = ROOT / "data"
OVERPASS_URLS = (
    "https://overpass-api.de/api/interpreter",
    "https://z.overpass-api.de/api/interpreter",
    "https://lz4.overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
)
USER_AGENT = "DarkStoreSiteSelector/0.1 (educational prototype; OSM attribution required)"


def _bbox_tuple(bbox: dict[str, float]) -> tuple[float, float, float, float]:
    return bbox["south"], bbox["west"], bbox["north"], bbox["east"]


def download_osm(bbox: dict[str, float], dest: Path) -> dict[str, Any]:
    south, west, north, east = _bbox_tuple(bbox)
    query = f"""
    [out:json][timeout:180];
    (
      way["highway"]({south},{west},{north},{east});
      way["railway"]({south},{west},{north},{east});
      way["natural"="water"]({south},{west},{north},{east});
      way["waterway"="riverbank"]({south},{west},{north},{east});
      relation["natural"="water"]({south},{west},{north},{east});
    );
    (._;>;);
    out body;
    """
    last_error = None
    for attempt in range(3):
        for url in OVERPASS_URLS:
            try:
                response = requests.post(
                    url,
                    data={"data": query},
                    headers={"User-Agent": USER_AGENT},
                    timeout=180,
                )
                response.raise_for_status()
                content_type = response.headers.get("content-type", "")
                if "json" not in content_type and not response.text.lstrip().startswith("{"):
                    raise RuntimeError(f"{url} returned non-JSON ({response.status_code})")
                payload = response.json()
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(json.dumps(payload), encoding="utf-8")
                return payload
            except Exception as exc:  # noqa: BLE001 - try the next Overpass mirror
                last_error = exc
        time.sleep(2 + attempt * 2)
    raise RuntimeError(f"OpenStreetMap download failed: {last_error}")


def _road_class(highway: str, assumptions: dict[str, Any]) -> str | None:
    routing = assumptions["routing"]
    if highway in routing["arterial_highway_tags"]:
        return "arterial"
    if highway in routing["local_highway_tags"]:
        return "local"
    return None


def _is_oneway(tags: dict[str, str]) -> int:
    value = tags.get("oneway", "no")
    if value in {"yes", "true", "1"}:
        return 1
    if value == "-1":
        return -1
    if tags.get("junction") == "roundabout":
        return 1
    return 0


def build_graph(osm: dict[str, Any], assumptions: dict[str, Any]) -> dict[str, Any]:
    nodes: dict[str, dict[str, float]] = {}
    ways = []
    water_rings: list[list[list[float]]] = []
    rail_ways: list[list[list[float]]] = []

    for element in osm.get("elements", []):
        if element.get("type") == "node":
            nodes[str(element["id"])] = {"lat": element["lat"], "lon": element["lon"]}
        elif element.get("type") == "way":
            ways.append(element)

    node_coords = {node_id: (data["lat"], data["lon"]) for node_id, data in nodes.items()}
    edges = []
    used_nodes: set[str] = set()

    for way in ways:
        tags = way.get("tags") or {}
        refs = [str(ref) for ref in way.get("nodes", [])]
        coords = [[node_coords[ref][0], node_coords[ref][1]] for ref in refs if ref in node_coords]
        if tags.get("natural") == "water" or tags.get("waterway") == "riverbank":
            if len(coords) >= 3:
                water_rings.append(coords)
            continue
        if "railway" in tags:
            if len(coords) >= 2:
                rail_ways.append(coords)
            continue
        highway = tags.get("highway")
        road_class = _road_class(highway, assumptions) if highway else None
        if not road_class or len(refs) < 2:
            continue
        direction = _is_oneway(tags)
        pairs = list(zip(refs, refs[1:]))
        if direction == -1:
            pairs = [(b, a) for a, b in pairs]
            direction = 1
        for start, end in pairs:
            if start not in node_coords or end not in node_coords:
                continue
            lat1, lon1 = node_coords[start]
            lat2, lon2 = node_coords[end]
            length_m = haversine_m(lat1, lon1, lat2, lon2)
            if length_m <= 0:
                continue
            edges.append(
                {
                    "u": start,
                    "v": end,
                    "length_m": length_m,
                    "highway": highway,
                    "road_class": road_class,
                    "name": tags.get("name"),
                    "bridge": tags.get("bridge") == "yes",
                    "way_id": way["id"],
                }
            )
            used_nodes.add(start)
            used_nodes.add(end)
            if direction == 0:
                edges.append(
                    {
                        "u": end,
                        "v": start,
                        "length_m": length_m,
                        "highway": highway,
                        "road_class": road_class,
                        "name": tags.get("name"),
                        "bridge": tags.get("bridge") == "yes",
                        "way_id": way["id"],
                    }
                )

    graph_nodes = {node_id: nodes[node_id] for node_id in used_nodes}
    return {
        "label": "OpenStreetMap road graph. © OpenStreetMap contributors.",
        "nodes": graph_nodes,
        "edges": edges,
        "water_rings": water_rings,
        "rail_ways": rail_ways,
        "attribution": "© OpenStreetMap contributors",
    }


def _cell_type_for(row: int, col: int, water: bool) -> tuple[str, str, float]:
    if water:
        return "parks_lakes", "mixed_households", 0.0
    key = (row * 37 + col * 91 + row * col * 7) % 10
    if key < 2:
        return "dense_apartments", "young_professionals", 900.0
    if key < 6:
        return "mixed_residential", "mixed_households", 500.0
    if key < 8:
        return "offices", "mixed_households", 1500.0
    return "villas", "older_residential", 400.0


def _zone_and_rent(lat: float, lon: float, bbox: dict[str, float], assumptions: dict[str, Any]) -> tuple[str, float]:
    mid_lat = (bbox["south"] + bbox["north"]) / 2
    mid_lon = (bbox["west"] + bbox["east"]) / 2
    dist = math.hypot(lat - mid_lat, lon - mid_lon)
    rents = assumptions["zone_lease_rent_inr_per_sqft_month"]
    if dist < 0.015:
        zone = "premium_core"
    elif dist < 0.03:
        zone = "mid"
    else:
        zone = "fringe"
    rent = (rents[zone]["min"] + rents[zone]["max"]) / 2
    return zone, rent


def build_grid(graph: dict[str, Any], assumptions: dict[str, Any], bbox: dict[str, float]) -> dict[str, Any]:
    cell_m = float(assumptions["demand_grid"]["cell_size_m"])
    west_south = to_utm(bbox["west"], bbox["south"])
    east_north = to_utm(bbox["east"], bbox["north"])
    min_e, max_e = sorted([west_south[0], east_north[0]])
    min_n, max_n = sorted([west_south[1], east_north[1]])
    cols = max(1, int(math.ceil((max_e - min_e) / cell_m)))
    rows = max(1, int(math.ceil((max_n - min_n) / cell_m)))
    rates = assumptions["demand_grid"]["order_rate_per_day_per_1000"]
    frequencies = assumptions["demand_grid"]["frequency_multipliers"]
    water_rings = [[(lat, lon) for lat, lon in ring] for ring in graph.get("water_rings", [])]
    node_items = list(graph["nodes"].items())

    cells = []
    for row in range(rows):
        for col in range(cols):
            easting = min_e + (col + 0.5) * cell_m
            northing = min_n + (row + 0.5) * cell_m
            lat, lon = to_wgs84(easting, northing)
            water = any(point_in_ring(lat, lon, ring) for ring in water_rings if len(ring) >= 3)
            cell_type, frequency, population = _cell_type_for(row, col, water)
            demand = cell_market_demand(population, rates[cell_type], frequencies[frequency])
            zone, rent = _zone_and_rent(lat, lon, bbox, assumptions)
            nearest = None
            nearest_dist = float("inf")
            for node_id, node in node_items:
                dist = haversine_m(lat, lon, node["lat"], node["lon"])
                if dist < nearest_dist:
                    nearest_dist = dist
                    nearest = node_id
            sw_lat, sw_lon = to_wgs84(min_e + col * cell_m, min_n + row * cell_m)
            ne_lat, ne_lon = to_wgs84(min_e + (col + 1) * cell_m, min_n + (row + 1) * cell_m)
            cells.append(
                {
                    "id": f"{row}_{col}",
                    "row": row,
                    "col": col,
                    "lat": lat,
                    "lon": lon,
                    "bounds": [[sw_lat, sw_lon], [ne_lat, ne_lon]],
                    "cell_type": cell_type,
                    "frequency": frequency,
                    "population": population,
                    "market_demand": demand,
                    "nearest_node": nearest,
                    "nearest_node_m": nearest_dist,
                    "zone": zone,
                    "lease_rent_inr_per_sqft_month": rent,
                    "placeholder": True,
                }
            )
    return {
        "label": "PLACEHOLDER demand grid — households, workers, cell type, and rents are illustrative, not measured.",
        "cell_size_m": cell_m,
        "rows": rows,
        "cols": cols,
        "cells": cells,
    }


def _pick_spread(cells: list[dict[str, Any]], count: int, offset: int) -> list[dict[str, Any]]:
    usable = [cell for cell in cells if cell["cell_type"] != "parks_lakes" and cell["nearest_node"]]
    if not usable:
        return []
    step = max(1, len(usable) // max(count, 1))
    picked = []
    index = offset % len(usable)
    while len(picked) < count and len(picked) < len(usable):
        candidate = usable[index % len(usable)]
        if candidate not in picked:
            picked.append(candidate)
        index += step
    return picked


def build_placeholders(
    graph: dict[str, Any],
    grid: dict[str, Any],
    assumptions: dict[str, Any],
) -> dict[str, Any]:
    cells = grid["cells"]
    store_cells = _pick_spread(cells, int(assumptions["placeholder_sites"]["existing_store_count"]), 3)
    plot_cells = _pick_spread(cells, int(assumptions["placeholder_sites"]["empty_plot_count"]), 11)
    flood_way_ids = []
    south = assumptions["study_area"]["bbox"]["south"]
    north = assumptions["study_area"]["bbox"]["north"]
    flood_cut = south + 0.28 * (north - south)
    for edge in graph["edges"]:
        node = graph["nodes"][edge["u"]]
        if node["lat"] < flood_cut and edge["road_class"] == "local":
            flood_way_ids.append(edge["way_id"])
    flood_way_ids = sorted(set(flood_way_ids))[:40]
    stores = []
    for index, cell in enumerate(store_cells, start=1):
        stores.append(
            {
                "id": f"store_{index}",
                "name": f"PLACEHOLDER existing store {index}",
                "lat": cell["lat"],
                "lon": cell["lon"],
                "cell_id": cell["id"],
                "lease_rent_inr_per_sqft_month": cell["lease_rent_inr_per_sqft_month"],
                "placeholder": True,
            }
        )
    plots = []
    for index, cell in enumerate(plot_cells, start=1):
        plots.append(
            {
                "id": f"plot_{index}",
                "name": f"Empty plot {index} (placeholder)",
                "lat": cell["lat"],
                "lon": cell["lon"],
                "cell_id": cell["id"],
                "lease_rent_inr_per_sqft_month": cell["lease_rent_inr_per_sqft_month"],
                "placeholder": True,
            }
        )
    return {
        "label": "PLACEHOLDER stores, plots, flood roads, and closures — not a property list or measured flood map.",
        "existing_stores": stores,
        "empty_plots": plots,
        "flood_prone_way_ids": flood_way_ids,
        "construction_closures": [],
        "gated_campus_entry_nodes": [],
    }


def prepare_study_area(
    assumptions: dict[str, Any] | None = None,
    bbox: dict[str, float] | None = None,
    city: str | None = None,
    output_dir: Path | None = None,
    osm_payload: dict[str, Any] | None = None,
) -> dict[str, Path]:
    assumptions = assumptions or load_assumptions()
    bbox = bbox or assumptions["study_area"]["bbox"]
    city = city or assumptions["study_area"]["city"]
    output_dir = output_dir or DATA_DIR
    output_dir.mkdir(parents=True, exist_ok=True)
    raw_path = output_dir / "osm_raw.json"
    if osm_payload is None:
        if raw_path.exists():
            osm_payload = json.loads(raw_path.read_text(encoding="utf-8"))
        else:
            osm_payload = download_osm(bbox, raw_path)
    else:
        raw_path.write_text(json.dumps(osm_payload), encoding="utf-8")

    graph = build_graph(osm_payload, assumptions)
    grid = build_grid(graph, assumptions, bbox)
    placeholders = build_placeholders(graph, grid, assumptions)
    meta = {
        "city": city,
        "bbox": bbox,
        "attribution": "© OpenStreetMap contributors",
        "placeholder_label": assumptions["label"],
        "study_area_label": assumptions["study_area"]["label"],
    }
    paths = {
        "graph": output_dir / "graph.json",
        "grid": output_dir / "grid.json",
        "placeholders": output_dir / "placeholders.json",
        "meta": output_dir / "meta.json",
        "raw": raw_path,
    }
    paths["graph"].write_text(json.dumps(graph), encoding="utf-8")
    paths["grid"].write_text(json.dumps(grid), encoding="utf-8")
    paths["placeholders"].write_text(json.dumps(placeholders), encoding="utf-8")
    paths["meta"].write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return paths


if __name__ == "__main__":
    written = prepare_study_area()
    for name, path in written.items():
        print(f"{name}: {path}")
