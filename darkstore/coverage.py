"""Shortest-path coverage on the prepared OSM graph."""

from __future__ import annotations

from typing import Any

import networkx as nx

from darkstore.geo import nearest_node_id


CONDITIONS = ("normal", "peak", "rain")


def travel_time_minutes(length_m: float, speed_kmh: float) -> float:
    if speed_kmh <= 0:
        return float("inf")
    return (length_m / 1000.0) / speed_kmh * 60.0


def condition_speed_kmh(road_class: str, condition: str, assumptions: dict[str, Any]) -> float:
    speeds = assumptions["speeds_kmh"]
    base = speeds["arterial_base"] if road_class == "arterial" else speeds["local_base"]
    multiplier = speeds["multipliers"][condition][road_class]
    return base * multiplier


def build_condition_graph(
    graph: dict[str, Any],
    placeholders: dict[str, Any],
    assumptions: dict[str, Any],
    condition: str,
) -> nx.DiGraph:
    closed_ways = set(placeholders.get("construction_closures") or [])
    if condition == "rain":
        closed_ways.update(placeholders.get("flood_prone_way_ids") or [])
    digraph = nx.DiGraph()
    for node_id, node in graph["nodes"].items():
        digraph.add_node(node_id, lat=node["lat"], lon=node["lon"])
    for edge in graph["edges"]:
        if edge["way_id"] in closed_ways:
            continue
        speed = condition_speed_kmh(edge["road_class"], condition, assumptions)
        minutes = travel_time_minutes(edge["length_m"], speed)
        digraph.add_edge(edge["u"], edge["v"], minutes=minutes, length_m=edge["length_m"])
    return digraph


def reachable_nodes(digraph: nx.DiGraph, source: str, ride_minutes: float) -> set[str]:
    if source not in digraph:
        return set()
    lengths = nx.single_source_dijkstra_path_length(
        digraph, source, cutoff=ride_minutes, weight="minutes"
    )
    return set(lengths)


def snap_node(graph: dict[str, Any], lat: float, lon: float) -> str | None:
    nodes = {node_id: (node["lat"], node["lon"]) for node_id, node in graph["nodes"].items()}
    return nearest_node_id(lat, lon, nodes)


def covered_cells(grid: dict[str, Any], reachable: set[str]) -> list[dict[str, Any]]:
    covered = []
    for cell in grid["cells"]:
        node_id = cell.get("nearest_node")
        if node_id and node_id in reachable:
            covered.append(cell)
    return covered
