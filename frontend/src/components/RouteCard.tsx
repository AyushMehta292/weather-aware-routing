import { Award, Clock, Wind } from "lucide-react";
import type { RiskLevel, RouteOption } from "../types";
import {
  RISK_BG,
  RISK_COLORS,
  RISK_TEXT,
  formatDuration,
  formatShortTime,
} from "../utils/format";

interface RouteCardProps {
  route: RouteOption;
  selected: boolean;
  onSelect: () => void;
}

const LEVELS: RiskLevel[] = ["low", "moderate", "high", "severe", "no_travel"];

export default function RouteCard({ route, selected, onSelect }: RouteCardProps) {
  const { summary } = route;
  const totalMiles = Math.max(route.distance_miles, 0.1);

  return (
    <button
      type="button"
      className={`route-card ${selected ? "selected" : ""}`}
      onClick={onSelect}
    >
      <div className="route-card-top">
        <div className="route-name">
          <span>{route.name}</span>
          {route.is_recommended && (
            <span className="rec-badge">
              <Award size={11} />
              Recommended
            </span>
          )}
        </div>
        <span
          className="risk-pill"
          style={{
            background: RISK_BG[summary.overall_level],
            color: RISK_TEXT[summary.overall_level],
          }}
        >
          {summary.overall_label}
        </span>
      </div>

      <div className="route-metrics tabular">
        <span>
          <strong>{formatDuration(route.duration_seconds)}</strong>
        </span>
        <span>{route.distance_miles.toLocaleString()} mi</span>
        <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
          <Clock size={12} />
          ETA {formatShortTime(route.eta)}
        </span>
      </div>

      <div className="risk-bar" aria-label="Risk breakdown by miles">
        {LEVELS.map((lvl) => {
          const miles = summary.miles_by_level[lvl] ?? 0;
          if (miles <= 0) return null;
          const pct = Math.max(2, (miles / totalMiles) * 100);
          return (
            <div
              key={lvl}
              title={`${lvl.replace("_", " ")}: ${miles.toFixed(0)} mi`}
              style={{
                width: `${pct}%`,
                background: RISK_COLORS[lvl],
              }}
            />
          );
        })}
      </div>

      <div className="route-stats-mini tabular">
        <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
          <Wind size={12} />
          Peak {summary.peak_wind_mph.toFixed(0)} mph
        </span>
        <span>
          {summary.no_travel_miles > 0
            ? `${summary.no_travel_miles.toFixed(0)} mi No Travel`
            : summary.severe_miles > 0
            ? `${summary.severe_miles.toFixed(0)} mi Severe`
            : summary.high_miles > 0
            ? `${summary.high_miles.toFixed(0)} mi High`
            : `Avg risk ${summary.avg_risk.toFixed(2)}`}
        </span>
      </div>

      {route.is_recommended && route.recommendation_reason && (
        <div className="route-reason">{route.recommendation_reason}</div>
      )}
    </button>
  );
}
