import json
from datetime import datetime, timedelta, timezone
from typing import Any

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from .geo import build_corridor_grid, sample_route_checkpoints
from .risk import evaluate_checkpoint_risk, rank_routes, summarize_route_risk
from .services import (
    ExternalServiceError,
    build_corridor_heatmap_from_forecasts,
    extract_weather_at_time,
    fetch_candidate_routes,
    fetch_hourly_weather_batch,
    geocode_places,
)

VALID_INTERVALS = {10, 25, 50}


@require_GET
def health(request):
    return JsonResponse({"status": "ok"})


@require_GET
def geocode(request):
    q = request.GET.get("q", "").strip()
    if len(q) < 2:
        return JsonResponse({"results": []})

    try:
        results = geocode_places(q, limit=5)
        return JsonResponse({"results": results})
    except ExternalServiceError as exc:
        return JsonResponse({"error": str(exc)}, status=502)


def _resolve_location(value: Any, field_name: str) -> dict[str, Any]:
    if isinstance(value, dict) and "lat" in value and "lon" in value:
        return {
            "label": str(value.get("label") or f"{value['lat']}, {value['lon']}"),
            "lat": float(value["lat"]),
            "lon": float(value["lon"]),
        }

    query = value.get("label", "") if isinstance(value, dict) else str(value or "")
    query = query.strip()
    if not query:
        raise ValueError(f"Missing {field_name}.")

    matches = geocode_places(query, limit=1)
    if not matches:
        raise ValueError(f"Could not find location for {field_name}: '{query}'.")
    return matches[0]


def _parse_departure(raw: Any) -> datetime:
    if not raw:
        now = datetime.now(timezone.utc)
        return (now + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)

    text = str(raw).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


@csrf_exempt
@require_POST
def analyze_routes(request):
    try:
        body = json.loads(request.body.decode("utf-8") or "{}")
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON body."}, status=400)

    try:
        origin = _resolve_location(body.get("origin"), "origin")
        destination = _resolve_location(body.get("destination"), "destination")
        departure_dt = _parse_departure(body.get("departure_time"))
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    except ExternalServiceError as exc:
        return JsonResponse({"error": str(exc)}, status=502)

    try:
        load_weight_lb = float(body.get("load_weight_lb", 40000))
    except (TypeError, ValueError):
        return JsonResponse({"error": "load_weight_lb must be a number."}, status=400)

    if load_weight_lb < 0 or load_weight_lb > 120000:
        return JsonResponse(
            {"error": "load_weight_lb must be between 0 and 120,000 lb."}, status=400
        )

    try:
        interval = int(body.get("sample_interval_miles", 25))
    except (TypeError, ValueError):
        return JsonResponse({"error": "sample_interval_miles must be 10, 25, or 50."}, status=400)

    if interval not in VALID_INTERVALS:
        return JsonResponse({"error": "sample_interval_miles must be 10, 25, or 50."}, status=400)

    try:
        routes = fetch_candidate_routes(
            (origin["lat"], origin["lon"]),
            (destination["lat"], destination["lon"]),
            target_count=3,
        )
    except ExternalServiceError as exc:
        return JsonResponse({"error": str(exc)}, status=502)

    # Sample checkpoints along each route
    all_coords: list[tuple[float, float]] = []
    max_eta = departure_dt
    route_cp_slices: list[tuple[int, int]] = []

    for route in routes:
        cps = sample_route_checkpoints(
            coordinates=route["geometry"]["coordinates"],
            total_distance_miles=route["distance_miles"],
            total_duration_seconds=route["duration_seconds"],
            departure_dt=departure_dt,
            interval_miles=interval,
        )
        route["checkpoints"] = cps
        start_idx = len(all_coords)
        for cp in cps:
            all_coords.append((cp["lat"], cp["lon"]))
            eta_dt = datetime.fromisoformat(cp["eta"])
            if eta_dt > max_eta:
                max_eta = eta_dt
        route_cp_slices.append((start_idx, len(all_coords)))

    route_geometries = [r["geometry"]["coordinates"] for r in routes]
    grid_points = build_corridor_grid(route_geometries, max_points=36)

    # Fetch checkpoint weather and 0-48h corridor heatmap grid in one unified batch
    # so 10-mile sampling doesn't burst Open-Meteo's rate limit.
    weather_end_dt = max(max_eta + timedelta(hours=1), departure_dt + timedelta(hours=48))
    combined_coords = all_coords + grid_points
    try:
        combined_forecasts = fetch_hourly_weather_batch(
            combined_coords, departure_dt, weather_end_dt
        )
    except ExternalServiceError as exc:
        return JsonResponse({"error": str(exc)}, status=502)

    cp_forecasts = combined_forecasts[: len(all_coords)]
    grid_forecasts = combined_forecasts[len(all_coords) :]
    heatmap = build_corridor_heatmap_from_forecasts(
        grid_points, grid_forecasts, departure_dt, load_weight_lb
    )

    # Attach weather & risk evaluation to each checkpoint and summarize each route
    for route, (start_idx, end_idx) in zip(routes, route_cp_slices):
        slice_fc = cp_forecasts[start_idx:end_idx]
        for cp, fc in zip(route["checkpoints"], slice_fc):
            eta_dt = datetime.fromisoformat(cp["eta"])
            weather = extract_weather_at_time(fc, eta_dt)
            risk = evaluate_checkpoint_risk(
                wind_mph=weather["wind_mph"],
                rain_in_hr=weather["rain_in_hr"],
                snow_in_hr=weather["snow_in_hr"],
                load_weight_lb=load_weight_lb,
            )
            cp["weather"] = weather
            cp["risk"] = risk.to_dict()

        route["summary"] = summarize_route_risk(route["checkpoints"])
        route["eta"] = (departure_dt + timedelta(seconds=route["duration_seconds"])).isoformat()

    ranked_routes = rank_routes(routes)

    return JsonResponse(
        {
            "origin": origin,
            "destination": destination,
            "departure_time": departure_dt.isoformat(),
            "load_weight_lb": load_weight_lb,
            "sample_interval_miles": interval,
            "recommended_route_id": ranked_routes[0]["id"] if ranked_routes else None,
            "routes": ranked_routes,
            "heatmap": heatmap,
        }
    )
