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

    primary_mid = _route_midpoint(routes[0]["geometry"]["coordinates"])
    formatted: list[dict[str, Any]] = []
    for idx, r in enumerate(routes[:target_count]):
        dist_miles = r["distance"] / METERS_PER_MILE
        leg_summaries = [leg.get("summary", "").strip() for leg in r.get("legs", []) if leg.get("summary")]
        via_hint = ", ".join(dict.fromkeys(leg_summaries))

        if via_hint:
            short_via = ", ".join(p.strip() for p in via_hint.split(",")[:2])
            label = f"Route {idx + 1} · {short_via}"
        elif idx == 0:
            label = "Route 1 · Primary"
        else:
            alt_mid = _route_midpoint(r["geometry"]["coordinates"])
            dlat = alt_mid[0] - primary_mid[0]
            dlon = alt_mid[1] - primary_mid[1]
            if abs(dlat) >= abs(dlon):
                corridor = "Northern Alt" if dlat >= 0 else "Southern Alt"
            else:
                corridor = "Eastern Alt" if dlon >= 0 else "Western Alt"
            label = f"Route {idx + 1} · {corridor}"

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


import time as _time

_WEATHER_CACHE: dict[tuple[float, float, str, str], tuple[float, dict[str, Any]]] = {}
_CACHE_TTL_SECONDS = 600.0
_CACHE_MAX_ENTRIES = 500


def _fetch_open_meteo_chunk(
    chunk: list[tuple[float, float]],
    start_date: str,
    end_date: str,
) -> list[dict[str, Any]]:
    params = {
        "latitude": ",".join(f"{lat:.3f}" for lat, _ in chunk),
        "longitude": ",".join(f"{lon:.3f}" for _, lon in chunk),
        "hourly": "wind_speed_10m,rain,snowfall,temperature_2m,weather_code",
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "temperature_unit": "fahrenheit",
        "timezone": "UTC",
        "start_date": start_date,
        "end_date": end_date,
    }

    last_exc: Exception | None = None
    for attempt in range(3):
        try:
            resp = _session.get(
                "https://api.open-meteo.com/v1/forecast",
                params=params,
                timeout=REQUEST_TIMEOUT,
            )
            if resp.status_code == 429 and attempt < 2:
                _time.sleep(0.8 * (attempt + 1))
                continue
            resp.raise_for_status()
            payload = resp.json()
            # Open-Meteo returns a dict for 1 coordinate and a list for >1 coordinates.
            if isinstance(payload, dict):
                return [payload]
            return payload
        except Exception as exc:
            last_exc = exc
            if attempt < 2:
                _time.sleep(0.5 * (attempt + 1))

    raise ExternalServiceError(f"Weather forecast service unavailable: {last_exc}")


def _snap_to_weather_grid(
    coords: list[tuple[float, float]],
    max_unique: int = 75,
) -> tuple[list[tuple[float, float]], list[int]]:
    """
    Snap coordinates onto a spatial grid (~8-30 mi cells depending on route length)
    so 10-mile checkpoint sampling on long corridors stays within Open-Meteo's
    rate limits while keeping every checkpoint aligned to its exact ETA hour.
    """
    for cell_deg in (0.12, 0.20, 0.30, 0.45, 0.65):
        unique_coords: list[tuple[float, float]] = []
        key_to_idx: dict[tuple[int, int], int] = {}
        orig_to_unique: list[int] = []

        for lat, lon in coords:
            glat = round(round(lat / cell_deg) * cell_deg, 3)
            glon = round(round(lon / cell_deg) * cell_deg, 3)
            key = (int(round(glat * 1000)), int(round(glon * 1000)))
            if key not in key_to_idx:
                key_to_idx[key] = len(unique_coords)
                unique_coords.append((glat, glon))
            orig_to_unique.append(key_to_idx[key])

        if len(unique_coords) <= max_unique or cell_deg == 0.65:
            return unique_coords, orig_to_unique

    return coords, list(range(len(coords)))


def fetch_hourly_weather_batch(
    coords: list[tuple[float, float]],
    start_dt: Any,
    end_dt: Any,
    chunk_size: int = 80,
) -> list[dict[str, Any]]:
    """
    Fetch hourly weather forecasts for a list of (lat, lon) coordinates.
    Uses spatial grid snapping + a 10-minute in-memory TTL cache so switching
    between 10 / 25 / 50 mile intervals rarely triggers extra Open-Meteo calls.
    """
    if not coords:
        return []

    from datetime import datetime, timedelta, timezone

    now_utc = datetime.now(timezone.utc)
    min_allowed = (now_utc - timedelta(days=1)).date()
    max_allowed = (now_utc + timedelta(days=15)).date()

    s_date = max(min_allowed, min(max_allowed, start_dt.date()))
    e_date = max(s_date, min(max_allowed, end_dt.date()))
    start_str = s_date.isoformat()
    end_str = e_date.isoformat()

    unique_coords, orig_to_unique = _snap_to_weather_grid(coords, max_unique=75)

    now_ts = _time.monotonic()
    unique_results: list[dict[str, Any] | None] = [None] * len(unique_coords)
    missing_indices: list[int] = []

    for i, (lat, lon) in enumerate(unique_coords):
        cache_key = (lat, lon, start_str, end_str)
        cached = _WEATHER_CACHE.get(cache_key)
        if cached and (now_ts - cached[0]) < _CACHE_TTL_SECONDS:
            unique_results[i] = cached[1]
        else:
            missing_indices.append(i)

    # Fetch missing cells sequentially in large chunks (typically 1 HTTP request)
    for start in range(0, len(missing_indices), chunk_size):
        batch_indices = missing_indices[start : start + chunk_size]
        batch_coords = [unique_coords[i] for i in batch_indices]
        fetched = _fetch_open_meteo_chunk(batch_coords, start_str, end_str)

        if len(_WEATHER_CACHE) > _CACHE_MAX_ENTRIES:
            _WEATHER_CACHE.clear()

        for i, item in zip(batch_indices, fetched):
            unique_results[i] = item
            lat, lon = unique_coords[i]
            _WEATHER_CACHE[(lat, lon, start_str, end_str)] = (now_ts, item)

    return [unique_results[u_idx] or {} for u_idx in orig_to_unique]


def _parse_utc_hour(iso_hour: str) -> Any:
    from datetime import datetime, timezone

    return datetime.fromisoformat(iso_hour).replace(tzinfo=timezone.utc)


def extract_weather_at_time(forecast_item: dict[str, Any], target_dt: Any) -> dict[str, Any]:
    """Pick the hourly weather slot nearest to `target_dt`."""
    hourly = forecast_item.get("hourly", {})
    times: list[str] = hourly.get("time", [])
    if not times:
        return {
            "wind_mph": 0.0,
            "rain_in_hr": 0.0,
            "snow_in_hr": 0.0,
            "temp_f": None,
            "weather_code": 0,
            "forecast_time": target_dt.isoformat(),
        }

    # Compute hourly offset directly from first slot to avoid parsing every timestamp
    first_dt = _parse_utc_hour(times[0])
    diff_hours = round((target_dt - first_dt).total_seconds() / 3600.0)
    idx = max(0, min(len(times) - 1, int(diff_hours)))

    winds = hourly.get("wind_speed_10m", [])
    rains = hourly.get("rain", [])
    snows = hourly.get("snowfall", [])
    temps = hourly.get("temperature_2m", [])
    codes = hourly.get("weather_code", [])

    def _safe_float(arr: list[Any], i: int) -> float:
        val = arr[i] if i < len(arr) else None
        return float(val) if val is not None else 0.0

    temp_val = temps[idx] if idx < len(temps) and temps[idx] is not None else None
    code_val = int(codes[idx]) if idx < len(codes) and codes[idx] is not None else 0

    return {
        "wind_mph": round(_safe_float(winds, idx), 1),
        "rain_in_hr": round(_safe_float(rains, idx), 3),
        "snow_in_hr": round(_safe_float(snows, idx), 2),
        "temp_f": round(float(temp_val), 1) if temp_val is not None else None,
        "weather_code": code_val,
        "forecast_time": _parse_utc_hour(times[idx]).isoformat(),
    }


def build_corridor_heatmap_from_forecasts(
    grid_points: list[tuple[float, float]],
    forecasts: list[dict[str, Any]],
    departure_dt: Any,
    load_weight_lb: float,
) -> dict[str, Any]:
    """
    Build a 0-48 hour corridor weather heatmap payload from pre-fetched forecasts.
    Each frame contains compact [risk_score, wind_mph, rain_in_hr, snow_in_hr] tuples
    so the frontend can scrub across all 49 hours without extra network requests.
    """
    from datetime import timedelta
    from .risk import evaluate_checkpoint_risk

    if not grid_points:
        return {"hours": [], "points": [], "frames": []}

    # Align frame 0 to the departure hour
    base_hour = departure_dt.replace(minute=0, second=0, microsecond=0)
    hour_dts = [base_hour + timedelta(hours=h) for h in range(49)]
    hours_iso = [dt.isoformat() for dt in hour_dts]

    frames: list[list[list[float]]] = [[] for _ in range(49)]
    for fc in forecasts:
        hourly = fc.get("hourly", {})
        times = hourly.get("time", [])
        if not times:
            for h in range(49):
                frames[h].append([0, 0.0, 0.0, 0.0])
            continue

        first_dt = _parse_utc_hour(times[0])
        base_offset = round((base_hour - first_dt).total_seconds() / 3600.0)
        winds = hourly.get("wind_speed_10m", [])
        rains = hourly.get("rain", [])
        snows = hourly.get("snowfall", [])

        for h in range(49):
            idx = max(0, min(len(times) - 1, base_offset + h))
            w = float(winds[idx]) if idx < len(winds) and winds[idx] is not None else 0.0
            r = float(rains[idx]) if idx < len(rains) and rains[idx] is not None else 0.0
            s = float(snows[idx]) if idx < len(snows) and snows[idx] is not None else 0.0
            risk = evaluate_checkpoint_risk(w, r, s, load_weight_lb)
            frames[h].append([risk.score, round(w, 1), round(r, 3), round(s, 2)])

    return {
        "hours": hours_iso,
        "points": [[lon, lat] for lat, lon in grid_points],
        "frames": frames,
    }


def build_corridor_heatmap(
    route_geometries: list[list[list[float]]],
    departure_dt: Any,
    load_weight_lb: float,
) -> dict[str, Any]:
    from datetime import timedelta
    from .geo import build_corridor_grid

    grid_points = build_corridor_grid(route_geometries, max_points=36)
    if not grid_points:
        return {"hours": [], "points": [], "frames": []}
    forecasts = fetch_hourly_weather_batch(
        grid_points, departure_dt, departure_dt + timedelta(hours=48)
    )
    return build_corridor_heatmap_from_forecasts(
        grid_points, forecasts, departure_dt, load_weight_lb
    )

