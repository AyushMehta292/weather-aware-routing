import { useEffect } from "react";
import { Pause, Play } from "lucide-react";
import type { HeatmapData, HeatmapMetric } from "../types";
import { RISK_COLORS, formatEta } from "../utils/format";

interface HeatmapControlsProps {
  heatmap: HeatmapData;
  visible: boolean;
  hourIndex: number;
  metric: HeatmapMetric;
  playing: boolean;
  onToggleVisible: (next: boolean) => void;
  onChangeHour: (hour: number) => void;
  onChangeMetric: (metric: HeatmapMetric) => void;
  onTogglePlay: () => void;
}

const METRICS: Array<{ id: HeatmapMetric; label: string }> = [
  { id: "risk", label: "Risk" },
  { id: "wind", label: "Wind" },
  { id: "rain", label: "Rain" },
  { id: "snow", label: "Snow" },
];

export default function HeatmapControls({
  heatmap,
  visible,
  hourIndex,
  metric,
  playing,
  onToggleVisible,
  onChangeHour,
  onChangeMetric,
  onTogglePlay,
}: HeatmapControlsProps) {
  const maxHour = Math.max(0, heatmap.hours.length - 1);

  useEffect(() => {
    if (!playing || !visible) return;
    const id = window.setInterval(() => {
      onChangeHour(hourIndex >= maxHour ? 0 : hourIndex + 1);
    }, 280);
    return () => window.clearInterval(id);
  }, [playing, visible, hourIndex, maxHour, onChangeHour]);

  const currentIso = heatmap.hours[hourIndex] ?? "";

  const legendItems =
    metric === "wind"
      ? [
          { label: "<25 mph", color: RISK_COLORS.low },
          { label: "25–34", color: RISK_COLORS.moderate },
          { label: "35–44", color: RISK_COLORS.high },
          { label: "45–54", color: RISK_COLORS.severe },
          { label: "55+ mph", color: RISK_COLORS.no_travel },
        ]
      : metric === "rain"
      ? [
          { label: "<0.10 in/h", color: RISK_COLORS.low },
          { label: "0.10–0.25", color: RISK_COLORS.moderate },
          { label: "0.25–0.50", color: RISK_COLORS.high },
          { label: "0.50–1.00", color: RISK_COLORS.severe },
          { label: ">1.00", color: RISK_COLORS.no_travel },
        ]
      : metric === "snow"
      ? [
          { label: "<0.5 in/h", color: RISK_COLORS.low },
          { label: "0.5–1.0", color: RISK_COLORS.moderate },
          { label: "1.0–2.0", color: RISK_COLORS.high },
          { label: "2.0–3.0", color: RISK_COLORS.severe },
          { label: ">3.0", color: RISK_COLORS.no_travel },
        ]
      : [
          { label: "Low", color: RISK_COLORS.low },
          { label: "Moderate", color: RISK_COLORS.moderate },
          { label: "High", color: RISK_COLORS.high },
          { label: "Severe", color: RISK_COLORS.severe },
          { label: "No Travel", color: RISK_COLORS.no_travel },
        ];

  return (
    <div className="heatmap-dock" aria-label="Corridor weather forecast heatmap controls">
      <div className="heatmap-top">
        <div className="heatmap-title-group">
          <label className="heatmap-toggle">
            <input
              type="checkbox"
              checked={visible}
              onChange={(e) => onToggleVisible(e.target.checked)}
            />
            <span>Corridor Heatmap</span>
          </label>
          <span className="heatmap-time-badge tabular">
            +{hourIndex}h · {formatEta(currentIso)}
          </span>
        </div>

        <div className="metric-tabs" role="tablist" aria-label="Heatmap weather layer">
          {METRICS.map((m) => (
            <button
              key={m.id}
              type="button"
              role="tab"
              aria-selected={metric === m.id}
              className={`metric-tab ${metric === m.id ? "active" : ""}`}
              onClick={() => onChangeMetric(m.id)}
            >
              {m.label}
            </button>
          ))}
        </div>
      </div>

      <div className="slider-row">
        <button
          type="button"
          className="play-btn"
          onClick={onTogglePlay}
          disabled={!visible}
          aria-label={playing ? "Pause forecast playback" : "Play 48-hour forecast"}
        >
          {playing ? <Pause size={14} /> : <Play size={14} />}
        </button>

        <input
          id="forecast-slider"
          type="range"
          min={0}
          max={maxHour}
          step={1}
          value={hourIndex}
          disabled={!visible}
          className="forecast-slider"
          onChange={(e) => onChangeHour(Number(e.target.value))}
        />
      </div>

      <div className="heatmap-legend tabular">
        <div className="legend-items">
          {legendItems.map((item) => (
            <span key={item.label} className="legend-item">
              <span className="legend-swatch" style={{ background: item.color }} />
              {item.label}
            </span>
          ))}
        </div>
        <span>0–{maxHour}h forecast</span>
      </div>
    </div>
  );
}
