import concurrent.futures
import logging
from typing import Any

import requests

from .geo import haversine_miles, perpendicular_detour_point

logger = logging.getLogger(__name__)

METERS_PER_MILE = 1609.344
REQUEST_TIMEOUT = 15
USER_AGENT = "WeatherAwareTruckRouting/1.0"

_session = requests.Session()
_session.headers.update({"User-Agent": USER_AGENT})


class ExternalServiceError(Exception):
    pass


def geocode_places(query: str, limit: int = 5) -> list[dict[str, Any]]:
    """Search for cities/addresses via Photon with Nominatim as fallback."""
    q = query.strip()
    if len(q) < 2:
        return []

    try:
        resp = _session.get(
            "https://photon.komoot.io/api/",
            params={"q": q, "limit": limit, "lang": "en"},
            timeout=8,
        )
        resp.raise_for_status()
        features = resp.json().get("features", [])
        results: list[dict[str, Any]] = []
        seen: set[str] = set()
        for feat in features:
            props = feat.get("properties", {})
            coords = feat.get("geometry", {}).get("coordinates", [])
            if len(coords) < 2:
                continue
            lon, lat = float(coords[0]), float(coords[1])
            parts = [
                p
                for p in (
                    props.get("name"),
                    props.get("city") if props.get("city") != props.get("name") else None,
                    props.get("state"),
                    props.get("country"),
                )
                if p
            ]
            label = ", ".join(parts) or q
            if label in seen:
                continue
            seen.add(label)
            results.append({"label": label, "lat": round(lat, 5), "lon": round(lon, 5)})
        if results:
            return results
    except Exception as exc:
        logger.warning("Photon geocode failed, falling back to Nominatim: %s", exc)

    # Nominatim fallback
    try:
        resp = _session.get(
            "https://nominatim.openstreetmap.org/search",
            params={"q": q, "format": "json", "limit": limit, "addressdetails": 1},
            timeout=10,
        )
        resp.raise_for_status()
        items = resp.json()
        return [
            {
                "label": item.get("display_name", q),
                "lat": round(float(item["lat"]), 5),
                "lon": round(float(item["lon"]), 5),
            }
            for item in items
        ]
    except Exception as exc:
        raise ExternalServiceError(f"Geocoding lookup failed: {exc}") from exc


def _osrm_request(waypoints: list[tuple[float, float]], alternatives: int = 3) -> list[dict[str, Any]]:
    coord_str = ";".join(f"{lon:.5f},{lat:.5f}" for lat, lon in waypoints)
    url = f"https://router.project-osrm.org/route/v1/driving/{coord_str}"
    params = {
        "alternatives": str(alternatives) if len(waypoints) == 2 else "false",
        "overview": "full",
        "geometries": "geojson",
        "steps": "false",
    }
    resp = _session.get(url, params=params, timeout=REQUEST_TIMEOUT)
    resp.raise_for_status()
    data = resp.json()
    if data.get("code") != "Ok":
        return []
    return data.get("routes", [])


def _route_midpoint(coordinates: list[list[float]]) -> tuple[float, float]:
    mid = coordinates[len(coordinates) // 2]
    return float(mid[1]), float(mid[0])


def _is_duplicate_route(
    candidate: dict[str, Any],
    existing: list[dict[str, Any]],
) -> bool:
    cand_coords = candidate["geometry"]["coordinates"]
    cand_dist = candidate["distance"]
    cand_mid = _route_midpoint(cand_coords)
    min_sep_miles = max(3.0, (cand_dist / METERS_PER_MILE) * 0.03)

    for route in existing:
        dist_ratio = abs(route["distance"] - cand_dist) / max(cand_dist, 1.0)
        mid_sep = haversine_miles(*cand_mid, *_route_midpoint(route["geometry"]["coordinates"]))
        if dist_ratio < 0.02 and mid_sep < min_sep_miles:
            return True
    return False


def fetch_candidate_routes(
    origin: tuple[float, float],
    destination: tuple[float, float],
    target_count: int = 3,
) -> list[dict[str, Any]]:
    """
    Fetch up to `target_count` distinct driving routes from OSRM.
    OSRM often returns only 1-2 alternatives on long highway corridors, so we
    generate perpendicular waypoint detours in parallel when needed.
    """
    try:
        primary = _osrm_request([origin, destination], alternatives=target_count)
    except Exception as exc:
        raise ExternalServiceError(f"Routing service unavailable: {exc}") from exc

    if not primary:
        raise ExternalServiceError("No driving route found between origin and destination.")

    routes: list[dict[str, Any]] = []
    for r in primary:
        if not _is_duplicate_route(r, routes):
            routes.append(r)

    if len(routes) < target_count:
        # Try offset waypoints on both sides of the corridor in parallel
        detour_specs = [(0.11, 1), (0.11, -1), (0.20, 1), (0.20, -1)]
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            futures = [
                pool.submit(
                    _osrm_request,
                    [origin, perpendicular_detour_point(origin, destination, frac, side), destination],
                    1,
                )
                for frac, side in detour_specs
            ]
            for fut in futures:
                if len(routes) >= target_count:
                    break
                try:
                    detour_routes = fut.result()
                except Exception:
                    continue
                for dr in detour_routes:
                    # Reject wildly long detours (>1.45x primary distance)
                    if dr["distance"] > primary[0]["distance"] * 1.45:
                        continue
                    if not _is_duplicate_route(dr, routes):
                        routes.append(dr)
                        if len(routes) >= target_count:
                            break

    formatted: list[dict[str, Any]] = []
    for idx, r in enumerate(routes[:target_count]):
        dist_miles = r["distance"] / METERS_PER_MILE
        # Extract primary road hint from leg summary when OSRM provides one
        leg_summaries = [leg.get("summary", "").strip() for leg in r.get("legs", []) if leg.get("summary")]
        via_hint = ", ".join(dict.fromkeys(leg_summaries))
        label = f"Route {idx + 1}"
        if via_hint:
            # Keep highway summary short (first 2 segments)
            short_via = ", ".join(p.strip() for p in via_hint.split(",")[:2])
            label = f"Route {idx + 1} · via {short_via}"

        formatted.append(
            {
                "id": f"route-{idx + 1}",
                "name": label,
                "via": via_hint,
                "distance_miles": round(dist_miles, 1),
                "duration_seconds": round(float(r["duration"])),
                "geometry": r["geometry"],
            }
        )

    return formatted
