"""Geometry helpers for the road graph and demand grid."""

from __future__ import annotations

import math
from typing import Iterable

from pyproj import Transformer

WGS84_TO_UTM43 = Transformer.from_crs("EPSG:4326", "EPSG:32643", always_xy=True)
UTM43_TO_WGS84 = Transformer.from_crs("EPSG:32643", "EPSG:4326", always_xy=True)


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6_371_000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(a))


def to_utm(lon: float, lat: float) -> tuple[float, float]:
    easting, northing = WGS84_TO_UTM43.transform(lon, lat)
    return float(easting), float(northing)


def to_wgs84(easting: float, northing: float) -> tuple[float, float]:
    lon, lat = UTM43_TO_WGS84.transform(easting, northing)
    return float(lat), float(lon)


def nearest_node_id(
    lat: float,
    lon: float,
    nodes: dict[str, tuple[float, float]],
) -> str | None:
    best_id = None
    best_dist = float("inf")
    for node_id, (node_lat, node_lon) in nodes.items():
        dist = haversine_m(lat, lon, node_lat, node_lon)
        if dist < best_dist:
            best_dist = dist
            best_id = node_id
    return best_id


def point_in_ring(lat: float, lon: float, ring: Iterable[tuple[float, float]]) -> bool:
    points = list(ring)
    inside = False
    j = len(points) - 1
    for i, (lat_i, lon_i) in enumerate(points):
        lat_j, lon_j = points[j]
        intersects = ((lon_i > lon) != (lon_j > lon)) and (
            lat < (lat_j - lat_i) * (lon - lon_i) / ((lon_j - lon_i) or 1e-15) + lat_i
        )
        if intersects:
            inside = not inside
        j = i
    return inside
