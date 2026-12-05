# Weather-Aware Truck Routing (RouteGuard)

A React + Django web application that helps truck drivers and dispatchers compare 3 route options using ETA-aligned weather forecasts, load-weight wind rules, and a 0–48 hour corridor weather heatmap.

## Features

- **3 Route Options**: Uses OSRM driving routes and automatically generates perpendicular detour candidates when fewer than 3 distinct highway alternatives are returned.
- **ETA-Aligned Checkpoint Sampling**: Samples route polylines every **10, 25, or 50 miles** using haversine distance, computes each checkpoint's estimated arrival time from departure, and fetches the corresponding hourly forecast.
- **Weather Risk & Load Rules**: Evaluates wind, rain, and snow at each checkpoint and applies heavy-load wind escalations.
- **Transparent Route Recommendation**: Ranks routes by fewest No Travel miles, fewest Severe miles, fewest High miles, lowest distance-weighted average risk, and shortest travel time.
- **0–48 Hour Corridor Weather Heatmap**: GPU-accelerated MapLibre GL heatmap along the trip corridor with a 0–48h forecast slider, playback toggle, and switchable layers (`Risk`, `Wind`, `Rain`, `Snow`).

## Risk & Load Rules

| Condition | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind (mph) | < 25 | 25–34 | 35–44 | 45–54 | ≥ 55 |
| Rain (in/hr) | < 0.10 | 0.10–0.25 | 0.25–0.50 | 0.50–1.00 | > 1.00 |
| Snow (in/hr) | < 0.5 | 0.5–1.0 | 1.0–2.0 | 2.0–3.0 | > 3.0 |

**Load weight escalations:**
- Wind ≥ 55 mph → **No Travel** for any load
- Wind 45–54 mph + load > 30,000 lb → **No Travel**
- Wind 35–44 mph + load > 40,000 lb → **Severe**

## Tech Stack & External APIs

- **Backend**: Django 5 (stateless JSON API, no external database required)
- **Frontend**: React 19, TypeScript, Vite, MapLibre GL JS
- **External APIs** (all public, no API keys required):
  - **Routing**: OSRM (`router.project-osrm.org`)
  - **Weather**: Open-Meteo (`api.open-meteo.com`) — batched multi-coordinate hourly forecasts
  - **Geocoding**: Photon (`photon.komoot.io`) with Nominatim fallback

## Local Development

### 1. Backend (Django)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python backend/manage.py runserver 8000
```

Run backend unit tests:

```bash
python backend/manage.py test routing
```

### 2. Frontend (React + Vite)

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api/*` requests to `http://127.0.0.1:8000`.

## Deploying to Vercel

This repository is configured for **Vercel Services** (`vercel.json`) with two services in one project:

- `backend` (`root: "backend"`, Django WSGI `config.wsgi:application`) routed at `/api/*`
- `frontend` (`root: "frontend"`, Vite React SPA) routed at `/*`

1. Import this repository in Vercel from the repository root and select the **Services** framework preset.
2. Keep the default settings (Vercel reads `vercel.json` automatically; no environment variables are required).
3. Click **Deploy**, or run `vercel dev` locally to test both services together.

## Project Layout

```text
backend/
  requirements.txt           # Python dependencies for the Django service
  config/                    # Django settings, URLs, WSGI
  routing/
    geo.py                   # Haversine, checkpoint sampler, corridor grid
    risk.py                  # Risk thresholds, load rules, route ranking
    services.py              # Geocoding, OSRM 3-route builder, Open-Meteo batching
    views.py                 # /api/health/, /api/geocode/, /api/routes/analyze/
    tests.py                 # Unit tests for rules, sampling, and ranking
frontend/
  src/
    components/              # TripForm, LocationInput, MapView, HeatmapControls, RouteCard, CheckpointTable
    utils/format.ts          # Duration, ETA, and risk color helpers
    api.ts                   # Typed API client calling same-origin /api/*
vercel.json                  # Vercel Services config and public rewrites
```
