import { useEffect, useRef } from "react";
import maplibregl from "maplibre-gl";
import type { Checkpoint, HeatmapData, HeatmapMetric, LocationPoint, RouteOption } from "../types";
import { RISK_BG, RISK_COLORS, RISK_LABELS, RISK_TEXT, formatEta } from "../utils/format";

interface MapViewProps {
  origin: LocationPoint | null;
  destination: LocationPoint | null;
  routes: RouteOption[];
  selectedRouteId: string | null;
  focusedCheckpoint: Checkpoint | null;
  heatmap: HeatmapData | null;
  heatmapVisible: boolean;
  heatmapHour: number;
  heatmapMetric: HeatmapMetric;
  onSelectRoute: (routeId: string) => void;
}

const BASE_STYLE: maplibregl.StyleSpecification = {
  version: 8,
  sources: {
    "carto-positron": {
      type: "raster",
      tiles: [
        "https://a.basemaps.cartocdn.com/light_all/{z}/{x}/{y}@2x.png",
        "https://b.basemaps.cartocdn.com/light_all/{z}/{x}/{y}@2x.png",
        "https://c.basemaps.cartocdn.com/light_all/{z}/{x}/{y}@2x.png",
      ],
      tileSize: 256,
      attribution: "&copy; OpenStreetMap contributors &copy; CARTO",
    },
  },
  layers: [
    {
      id: "carto-positron-layer",
      type: "raster",
      source: "carto-positron",
      minzoom: 0,
      maxzoom: 19,
    },
  ],
};

function computeHeatWeight(
  tuple: [number, number, number, number],
  metric: HeatmapMetric
): number {
  const [riskScore, windMph, rainIn, snowIn] = tuple;
  switch (metric) {
    case "wind":
      return Math.min(1, windMph / 55);
    case "rain":
      return Math.min(1, rainIn / 1.0);
    case "snow":
      return Math.min(1, snowIn / 3.0);
    case "risk":
    default:
      // Keep a faint corridor footprint on clear days while scaling sharply for higher risk
      return Math.min(1, (riskScore + 0.18) / 4.18);
  }
}

function buildPopupHtml(cp: Checkpoint, routeName: string): string {
  const bg = RISK_BG[cp.risk.level];
  const color = RISK_TEXT[cp.risk.level];
  const label = RISK_LABELS[cp.risk.level];
  const reasons = cp.risk.reasons.join(" · ");

  return `
    <div class="cp-popup">
      <div class="cp-popup-header">
        <span class="tabular">Mile ${cp.mile_marker.toFixed(0)}</span>
        <span class="risk-pill" style="background:${bg};color:${color}">${label}</span>
      </div>
      <div style="color:#475569;font-size:11.5px">${routeName}</div>
      <div class="tabular" style="color:#0f172a;font-size:11.5px">ETA: ${formatEta(cp.eta)}</div>
      <div class="cp-popup-grid tabular">
        <div class="cp-popup-metric">
          <span>Wind</span>
          <strong>${cp.weather.wind_mph.toFixed(0)} mph</strong>
        </div>
        <div class="cp-popup-metric">
          <span>Rain</span>
          <strong>${cp.weather.rain_in_hr.toFixed(2)} in/h</strong>
        </div>
        <div class="cp-popup-metric">
          <span>Snow</span>
          <strong>${cp.weather.snow_in_hr.toFixed(1)} in/h</strong>
        </div>
      </div>
      <div style="font-size:11px;color:#475569;padding-top:2px">${reasons}</div>
    </div>
  `;
}

export default function MapView({
  origin,
  destination,
  routes,
  selectedRouteId,
  focusedCheckpoint,
  heatmap,
  heatmapVisible,
  heatmapHour,
  heatmapMetric,
  onSelectRoute,
}: MapViewProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const readyRef = useRef(false);
  const popupRef = useRef<maplibregl.Popup | null>(null);
  const markersRef = useRef<maplibregl.Marker[]>([]);
  const routesRef = useRef<RouteOption[]>(routes);
  const onSelectRef = useRef(onSelectRoute);

  routesRef.current = routes;
  onSelectRef.current = onSelectRoute;

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: BASE_STYLE,
      center: [-96.5, 39.5],
      zoom: 3.8,
      attributionControl: { compact: true },
    });

    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");

    map.on("load", () => {
      readyRef.current = true;

      map.addSource("heatmap-source", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });

      map.addSource("routes-source", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });

      map.addSource("checkpoints-source", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });

      // Corridor weather heatmap beneath route strokes
      map.addLayer({
        id: "weather-heatmap",
        type: "heatmap",
        source: "heatmap-source",
        paint: {
          "heatmap-weight": ["get", "weight"],
          "heatmap-intensity": ["interpolate", ["linear"], ["zoom"], 3, 0.9, 8, 1.4],
          "heatmap-radius": ["interpolate", ["linear"], ["zoom"], 3, 28, 6, 44, 9, 64],
          "heatmap-opacity": 0.68,
          "heatmap-color": [
            "interpolate",
            ["linear"],
            ["heatmap-density"],
            0.0,
            "rgba(16, 185, 129, 0)",
            0.15,
            "rgba(16, 185, 129, 0.35)",
            0.38,
            "rgba(234, 179, 8, 0.58)",
            0.62,
            "rgba(249, 115, 22, 0.72)",
            0.82,
            "rgba(220, 38, 38, 0.82)",
            1.0,
            "rgba(127, 29, 29, 0.92)",
          ],
        },
      });

      // Unselected alternative routes
      map.addLayer({
        id: "routes-alt-line",
        type: "line",
        source: "routes-source",
        filter: ["==", ["get", "selected"], false],
        layout: { "line-join": "round", "line-cap": "round" },
        paint: {
          "line-color": "#64748b",
          "line-width": 4,
          "line-opacity": 0.55,
          "line-dasharray": [2, 1.5],
        },
      });

      // Selected route casing + main stroke
      map.addLayer({
        id: "routes-active-casing",
        type: "line",
        source: "routes-source",
        filter: ["==", ["get", "selected"], true],
        layout: { "line-join": "round", "line-cap": "round" },
        paint: {
          "line-color": "#ffffff",
          "line-width": 8.5,
          "line-opacity": 0.92,
        },
      });

      map.addLayer({
        id: "routes-active-line",
        type: "line",
        source: "routes-source",
        filter: ["==", ["get", "selected"], true],
        layout: { "line-join": "round", "line-cap": "round" },
        paint: {
          "line-color": "#0b3b49",
          "line-width": 5,
          "line-opacity": 0.95,
        },
      });

      // Checkpoint circles colored by risk level
      map.addLayer({
        id: "checkpoints-circle",
        type: "circle",
        source: "checkpoints-source",
        paint: {
          "circle-radius": ["case", ["get", "selected"], 6.5, 4],
          "circle-opacity": ["case", ["get", "selected"], 0.96, 0.45],
          "circle-color": [
            "match",
            ["get", "risk_level"],
            "low",
            RISK_COLORS.low,
            "moderate",
            RISK_COLORS.moderate,
            "high",
            RISK_COLORS.high,
            "severe",
            RISK_COLORS.severe,
            "no_travel",
            RISK_COLORS.no_travel,
            RISK_COLORS.low,
          ],
          "circle-stroke-color": "#ffffff",
          "circle-stroke-width": ["case", ["get", "selected"], 2, 1],
        },
      });

      // Click alternative route line to select it
      map.on("click", "routes-alt-line", (e) => {
        const feat = e.features?.[0];
        const routeId = feat?.properties?.id;
        if (typeof routeId === "string") {
          onSelectRef.current(routeId);
        }
      });

      map.on("mouseenter", "routes-alt-line", () => {
        map.getCanvas().style.cursor = "pointer";
      });
      map.on("mouseleave", "routes-alt-line", () => {
        map.getCanvas().style.cursor = "";
      });

      // Hover & click popups on checkpoints
      const showCheckpointPopup = (e: maplibregl.MapLayerMouseEvent) => {
        const feat = e.features?.[0];
        if (!feat || feat.geometry.type !== "Point") return;
        const props = feat.properties;
        const route = routesRef.current.find((r) => r.id === props?.route_id);
        const cp = route?.checkpoints.find((c) => c.index === Number(props?.cp_index));
        if (!route || !cp) return;

        popupRef.current?.remove();
        popupRef.current = new maplibregl.Popup({
          closeButton: false,
          offset: 10,
        })
          .setLngLat(feat.geometry.coordinates as [number, number])
          .setHTML(buildPopupHtml(cp, route.name))
          .addTo(map);
      };

      map.on("mouseenter", "checkpoints-circle", (e) => {
        map.getCanvas().style.cursor = "pointer";
        showCheckpointPopup(e);
      });

      map.on("mouseleave", "checkpoints-circle", () => {
        map.getCanvas().style.cursor = "";
        popupRef.current?.remove();
      });

      map.on("click", "checkpoints-circle", (e) => {
        const feat = e.features?.[0];
        const routeId = feat?.properties?.route_id;
        if (typeof routeId === "string") {
          onSelectRef.current(routeId);
        }
        showCheckpointPopup(e);
      });
    });

    mapRef.current = map;

    return () => {
      popupRef.current?.remove();
      markersRef.current.forEach((m) => m.remove());
      markersRef.current = [];
      map.remove();
      mapRef.current = null;
      readyRef.current = false;
    };
  }, []);

  // Sync routes & checkpoints GeoJSON
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    const applyData = () => {
      const routeSource = map.getSource("routes-source") as maplibregl.GeoJSONSource | undefined;
      const cpSource = map.getSource("checkpoints-source") as maplibregl.GeoJSONSource | undefined;
      if (!routeSource || !cpSource) return;

      routeSource.setData({
        type: "FeatureCollection",
        features: routes.map((r) => ({
          type: "Feature",
          properties: {
            id: r.id,
            name: r.name,
            selected: r.id === selectedRouteId,
          },
          geometry: r.geometry,
        })),
      });

      const cpFeatures: GeoJSON.Feature<GeoJSON.Point>[] = [];
      for (const r of routes) {
        const isSel = r.id === selectedRouteId;
        for (const cp of r.checkpoints) {
          cpFeatures.push({
            type: "Feature",
            properties: {
              route_id: r.id,
              cp_index: cp.index,
              risk_level: cp.risk.level,
              selected: isSel,
            },
            geometry: {
              type: "Point",
              coordinates: [cp.lon, cp.lat],
            },
          });
        }
      }

      cpSource.setData({
        type: "FeatureCollection",
        features: cpFeatures,
      });
    };

    if (readyRef.current) {
      applyData();
    } else {
      map.once("load", applyData);
    }
  }, [routes, selectedRouteId]);

  // Fit bounds & update origin/destination pins when routes change
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    markersRef.current.forEach((m) => m.remove());
    markersRef.current = [];

    const makePin = (letter: string, bg: string) => {
      const el = document.createElement("div");
      el.style.width = "26px";
      el.style.height = "26px";
      el.style.borderRadius = "50%";
      el.style.background = bg;
      el.style.color = "#ffffff";
      el.style.border = "2.5px solid #ffffff";
      el.style.boxShadow = "0 2px 8px rgba(15,23,42,0.3)";
      el.style.display = "flex";
      el.style.alignItems = "center";
      el.style.justifyContent = "center";
      el.style.fontSize = "12px";
      el.style.fontWeight = "700";
      el.textContent = letter;
      return el;
    };

    if (origin) {
      markersRef.current.push(
        new maplibregl.Marker({ element: makePin("A", "#0b3b49") })
          .setLngLat([origin.lon, origin.lat])
          .addTo(map)
      );
    }
    if (destination) {
      markersRef.current.push(
        new maplibregl.Marker({ element: makePin("B", "#0f766e") })
          .setLngLat([destination.lon, destination.lat])
          .addTo(map)
      );
    }

    if (routes.length > 0) {
      const bounds = new maplibregl.LngLatBounds();
      for (const r of routes) {
        for (const coord of r.geometry.coordinates) {
          bounds.extend(coord);
        }
      }
      map.fitBounds(bounds, {
        padding: { top: 60, right: 60, bottom: 145, left: 60 },
        duration: 650,
      });
    }
  }, [routes, origin, destination]);

  // Fly to focused checkpoint when clicked from sidebar table
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !focusedCheckpoint) return;

    const route = routes.find((r) => r.id === selectedRouteId);
    map.easeTo({
      center: [focusedCheckpoint.lon, focusedCheckpoint.lat],
      zoom: Math.max(map.getZoom(), 7.5),
      duration: 500,
    });

    if (route) {
      popupRef.current?.remove();
      popupRef.current = new maplibregl.Popup({ closeButton: true, offset: 12 })
        .setLngLat([focusedCheckpoint.lon, focusedCheckpoint.lat])
        .setHTML(buildPopupHtml(focusedCheckpoint, route.name))
        .addTo(map);
    }
  }, [focusedCheckpoint, routes, selectedRouteId]);

  // Sync heatmap frame GeoJSON and visibility
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    const applyHeatmap = () => {
      const source = map.getSource("heatmap-source") as maplibregl.GeoJSONSource | undefined;
      if (!source || !map.getLayer("weather-heatmap")) return;

      map.setLayoutProperty(
        "weather-heatmap",
        "visibility",
        heatmapVisible && heatmap && heatmap.points.length > 0 ? "visible" : "none"
      );

      if (!heatmap || !heatmapVisible || heatmap.frames.length === 0) {
        source.setData({ type: "FeatureCollection", features: [] });
        return;
      }

      const safeIdx = Math.max(0, Math.min(heatmap.frames.length - 1, heatmapHour));
      const frame = heatmap.frames[safeIdx] ?? [];

      const features: GeoJSON.Feature<GeoJSON.Point>[] = heatmap.points.map((coord, i) => {
        const tuple = frame[i] ?? [0, 0, 0, 0];
        return {
          type: "Feature",
          properties: {
            weight: computeHeatWeight(tuple, heatmapMetric),
          },
          geometry: {
            type: "Point",
            coordinates: coord,
          },
        };
      });

      source.setData({
        type: "FeatureCollection",
        features,
      });
    };

    if (readyRef.current) {
      applyHeatmap();
    } else {
      map.once("load", applyHeatmap);
    }
  }, [heatmap, heatmapVisible, heatmapHour, heatmapMetric]);

  return <div ref={containerRef} className="map-container" />;
}
