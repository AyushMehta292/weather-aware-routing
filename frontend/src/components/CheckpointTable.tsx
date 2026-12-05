import type { Checkpoint } from "../types";
import { RISK_COLORS, RISK_LABELS, formatShortTime } from "../utils/format";

interface CheckpointTableProps {
  routeName: string;
  checkpoints: Checkpoint[];
  onFocusCheckpoint: (cp: Checkpoint) => void;
}

export default function CheckpointTable({
  routeName,
  checkpoints,
  onFocusCheckpoint,
}: CheckpointTableProps) {
  return (
    <div className="checkpoint-panel">
      <div className="checkpoint-panel-header">
        <span>{routeName} Checkpoints</span>
        <span className="tabular">{checkpoints.length} stops</span>
      </div>
      <div className="checkpoint-scroll">
        {checkpoints.map((cp) => {
          const wxParts = [`${cp.weather.wind_mph.toFixed(0)} mph`];
          if (cp.weather.rain_in_hr >= 0.01) {
            wxParts.push(`${cp.weather.rain_in_hr.toFixed(2)}" rain`);
          }
          if (cp.weather.snow_in_hr >= 0.05) {
            wxParts.push(`${cp.weather.snow_in_hr.toFixed(1)}" snow`);
          }

          return (
            <div
              key={cp.index}
              className="checkpoint-row tabular"
              role="button"
              tabIndex={0}
              onClick={() => onFocusCheckpoint(cp)}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  onFocusCheckpoint(cp);
                }
              }}
            >
              <strong>{cp.mile_marker.toFixed(0)} mi</strong>
              <span style={{ color: "#475569" }}>{formatShortTime(cp.eta)}</span>
              <span style={{ color: "#334155", fontSize: 11.5 }}>{wxParts[0]}</span>
              <span style={{ textAlign: "right", fontWeight: 500 }}>
                <span
                  className="checkpoint-dot"
                  style={{ background: RISK_COLORS[cp.risk.level] }}
                />
                {RISK_LABELS[cp.risk.level]}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
