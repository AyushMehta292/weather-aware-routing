import math
from datetime import datetime, timedelta
from typing import Any

EARTH_RADIUS_MILES = 3958.7613


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance between two WGS84 points in statute miles."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)

    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2.0) ** 2
    return 2.0 * EARTH_RADIUS_MILES * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def _interpolate_coord(p1: list[float], p2: list[float], fraction: float) -> tuple[float, float]:
    lon = p1[0] + (p2[0] - p1[0]) * fraction
    lat = p1[1] + (p2[1] - p1[1]) * fraction
    return lon, lat


def sample_route_checkpoints(
    coordinates: list[list[float]],
    total_distance_miles: float,
    total_duration_seconds: float,
    departure_dt: datetime,
    interval_miles: int,
) -> list[dict[str, Any]]:
    """
    Walk a GeoJSON LineString ([lon, lat]) and sample checkpoints every `interval_miles`,
    always including the origin (mile 0) and destination.
    """
    if not coordinates:
        return []

    if len(coordinates) == 1 or total_distance_miles <= 0:
        lon, lat = coordinates[0]
        return [
            {
                "index": 0,
                "lat": round(lat, 5),
                "lon": round(lon, 5),
                "mile_marker": 0.0,
                "segment_miles": round(max(total_distance_miles, 0.0), 2),
                "eta": departure_dt.isoformat(),
                "hours_from_departure": 0.0,
            }
        ]

    # Measure polyline length via haversine so interpolation matches OSRM's reported miles.
    cum_miles = [0.0]
    for i in range(1, len(coordinates)):
        lon1, lat1 = coordinates[i - 1]
        lon2, lat2 = coordinates[i]
        cum_miles.append(cum_miles[-1] + haversine_miles(lat1, lon1, lat2, lon2))

    poly_length = cum_miles[-1]
    if poly_length <= 0:
        poly_length = total_distance_miles
    scale = total_distance_miles / poly_length if poly_length > 0 else 1.0

    # Target distances along the route
    targets = [0.0]
    cursor = float(interval_miles)
    while cursor < total_distance_miles - 0.5:
        targets.append(cursor)
        cursor += float(interval_miles)
    targets.append(total_distance_miles)

    raw_points: list[dict[str, Any]] = []
    seg_idx = 0
    last_seg = len(coordinates) - 2

    for idx, target_mile in enumerate(targets):
        poly_target = target_mile / scale if scale > 0 else target_mile

        while seg_idx < last_seg and cum_miles[seg_idx + 1] < poly_target:
            seg_idx += 1

        seg_start = cum_miles[seg_idx]
        seg_end = cum_miles[seg_idx + 1]
        seg_len = seg_end - seg_start
        frac = 0.0 if seg_len <= 1e-9 else max(0.0, min(1.0, (poly_target - seg_start) / seg_len))
        lon, lat = _interpolate_coord(coordinates[seg_idx], coordinates[seg_idx + 1], frac)

        progress = min(1.0, target_mile / total_distance_miles) if total_distance_miles > 0 else 0.0
        elapsed_sec = total_duration_seconds * progress
        eta = departure_dt + timedelta(seconds=elapsed_sec)

        raw_points.append(
            {
                "index": idx,
                "lat": round(lat, 5),
                "lon": round(lon, 5),
                "mile_marker": round(target_mile, 1),
                "eta": eta.isoformat(),
                "hours_from_departure": round(elapsed_sec / 3600.0, 2),
            }
        )

    # Assign each checkpoint the miles halfway to its neighbors so totals sum to route distance.
    n = len(raw_points)
    for i in range(n):
        prev_mid = 0.0 if i == 0 else (raw_points[i - 1]["mile_marker"] + raw_points[i]["mile_marker"]) / 2.0
        next_mid = (
            total_distance_miles
            if i == n - 1
            else (raw_points[i]["mile_marker"] + raw_points[i + 1]["mile_marker"]) / 2.0
        )
        raw_points[i]["segment_miles"] = round(max(0.0, next_mid - prev_mid), 2)

    return raw_points


def perpendicular_detour_point(
    origin: tuple[float, float],
    destination: tuple[float, float],
    offset_fraction: float,
    side: int = 1,
) -> tuple[float, float]:
    """
    Compute a waypoint offset perpendicular to the midpoint of origin -> destination.
    Inputs and output are (lat, lon).
    """
    lat1, lon1 = origin
    lat2, lon2 = destination
    mid_lat = (lat1 + lat2) / 2.0
    mid_lon = (lon1 + lon2) / 2.0

    # Account for longitude compression at mid_lat so the perpendicular looks right geographically.
    cos_lat = max(0.2, math.cos(math.radians(mid_lat)))
    dx = (lon2 - lon1) * cos_lat
    dy = lat2 - lat1

    perp_x = -dy * offset_fraction * side
    perp_y = dx * offset_fraction * side

    out_lat = max(-85.0, min(85.0, mid_lat + perp_y))
    out_lon = max(-179.9, min(179.9, mid_lon + (perp_x / cos_lat)))
    return round(out_lat, 5), round(out_lon, 5)


def build_corridor_grid(
    route_geometries: list[list[list[float]]],
    max_points: int = 54,
) -> list[tuple[float, float]]:
    """
    Generate a deduplicated set of (lat, lon) sample points along and slightly flanking
    all candidate routes so the weather heatmap hugs the trip corridor.
    """
    if not route_geometries:
        return []

    all_lons = [pt[0] for geom in route_geometries for pt in geom]
    all_lats = [pt[1] for geom in route_geometries for pt in geom]
    span_lat = max(all_lats) - min(all_lats)
    span_lon = max(all_lons) - min(all_lons)
    span_deg = max(math.hypot(span_lat, span_lon), 0.35)

    # Lateral buffer ~7% of corridor length, clamped between ~15 mi and ~55 mi.
    lateral_deg = max(0.22, min(0.8, span_deg * 0.07))
    dedup_cell = max(0.12, span_deg / 18.0)

    candidates: list[tuple[float, float]] = []
    seen_cells: set[tuple[int, int]] = set()

    def _add(lat: float, lon: float) -> None:
        key = (round(lat / dedup_cell), round(lon / dedup_cell))
        if key not in seen_cells:
            seen_cells.add(key)
            candidates.append((round(lat, 4), round(lon, 4)))

    samples_per_route = max(6, min(14, max_points // max(1, len(route_geometries) * 2)))
    for geom in route_geometries:
        if len(geom) < 2:
            continue
        step = max(1, (len(geom) - 1) // samples_per_route)
        indices = list(range(0, len(geom), step))
        if indices[-1] != len(geom) - 1:
            indices.append(len(geom) - 1)

        for idx in indices:
            lon, lat = geom[idx]
            _add(lat, lon)

            # Flanking points perpendicular to local heading
            prev_pt = geom[max(0, idx - 1)]
            next_pt = geom[min(len(geom) - 1, idx + 1)]
            dx = next_pt[0] - prev_pt[0]
            dy = next_pt[1] - prev_pt[1]
            norm = math.hypot(dx, dy)
            if norm > 1e-6:
                px = -dy / norm
                py = dx / norm
                _add(lat + py * lateral_deg, lon + px * lateral_deg)
                _add(lat - py * lateral_deg, lon - px * lateral_deg)

    if len(candidates) <= max_points:
        return candidates

    # Uniformly downsample if we exceeded max_points
    stride = len(candidates) / max_points
    return [candidates[int(i * stride)] for i in range(max_points)]
