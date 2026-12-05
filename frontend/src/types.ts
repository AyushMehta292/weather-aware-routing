export type RiskLevel = "low" | "moderate" | "high" | "severe" | "no_travel";

export type SampleInterval = 10 | 25 | 50;

export type HeatmapMetric = "risk" | "wind" | "rain" | "snow";

export interface LocationPoint {
  label: string;
  lat: number;
  lon: number;
}

export interface CheckpointWeather {
  wind_mph: number;
  rain_in_hr: number;
  snow_in_hr: number;
  temp_f: number | null;
  weather_code: number;
  forecast_time: string;
}

export interface CheckpointRisk {
  level: RiskLevel;
  label: string;
  score: number;
  wind_level: RiskLevel;
  rain_level: RiskLevel;
  snow_level: RiskLevel;
  load_escalated: boolean;
  reasons: string[];
}

export interface Checkpoint {
  index: number;
  lat: number;
  lon: number;
  mile_marker: number;
  segment_miles: number;
  eta: string;
  hours_from_departure: number;
  weather: CheckpointWeather;
  risk: CheckpointRisk;
}

export interface RouteSummary {
  overall_level: RiskLevel;
  overall_label: string;
  max_score: number;
  avg_risk: number;
  miles_by_level: Record<RiskLevel, number>;
  no_travel_miles: number;
  severe_miles: number;
  high_miles: number;
  moderate_miles: number;
  low_miles: number;
  peak_wind_mph: number;
  peak_rain_in_hr: number;
  peak_snow_in_hr: number;
  load_escalated_checkpoints: number;
}

export interface RouteOption {
  id: string;
  name: string;
  via: string;
  rank: number;
  is_recommended: boolean;
  recommendation_reason: string;
  distance_miles: number;
  duration_seconds: number;
  eta: string;
  geometry: {
    type: "LineString";
    coordinates: [number, number][];
  };
  checkpoints: Checkpoint[];
  summary: RouteSummary;
}

export interface HeatmapData {
  hours: string[];
  points: [number, number][];
  // Per-hour list of [risk_score, wind_mph, rain_in_hr, snow_in_hr]
  frames: [number, number, number, number][][];
}

export interface AnalyzeRequest {
  origin: LocationPoint | string;
  destination: LocationPoint | string;
  departure_time: string;
  load_weight_lb: number;
  sample_interval_miles: SampleInterval;
}

export interface AnalyzeResponse {
  origin: LocationPoint;
  destination: LocationPoint;
  departure_time: string;
  load_weight_lb: number;
  sample_interval_miles: SampleInterval;
  recommended_route_id: string | null;
  routes: RouteOption[];
  heatmap: HeatmapData;
}
