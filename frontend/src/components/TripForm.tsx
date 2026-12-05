import type { FormEvent } from "react";
import { Loader2, Navigation } from "lucide-react";
import type { LocationPoint, SampleInterval } from "../types";
import LocationInput from "./LocationInput";

export interface TripFormState {
  originText: string;
  originPoint: LocationPoint | null;
  destinationText: string;
  destinationPoint: LocationPoint | null;
  departureLocal: string;
  loadWeightLb: number;
  sampleInterval: SampleInterval;
}

interface TripFormProps {
  form: TripFormState;
  loading: boolean;
  onChange: (next: TripFormState) => void;
  onSubmit: (form: TripFormState) => void;
}

const SAMPLE_PRESETS: Array<{
  label: string;
  origin: LocationPoint;
  destination: LocationPoint;
  loadWeightLb: number;
  interval: SampleInterval;
}> = [
  {
    label: "Chicago → Denver",
    origin: { label: "Chicago, IL", lat: 41.8781, lon: -87.6298 },
    destination: { label: "Denver, CO", lat: 39.7392, lon: -104.9903 },
    loadWeightLb: 45000,
    interval: 50,
  },
  {
    label: "Seattle → Salt Lake",
    origin: { label: "Seattle, WA", lat: 47.6062, lon: -122.3321 },
    destination: { label: "Salt Lake City, UT", lat: 40.7608, lon: -111.891 },
    loadWeightLb: 36000,
    interval: 25,
  },
  {
    label: "Dallas → Atlanta",
    origin: { label: "Dallas, TX", lat: 32.7767, lon: -96.797 },
    destination: { label: "Atlanta, GA", lat: 33.749, lon: -84.388 },
    loadWeightLb: 42000,
    interval: 25,
  },
];

export default function TripForm({ form, loading, onChange, onSubmit }: TripFormProps) {
  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!form.originText.trim() || !form.destinationText.trim()) return;
    onSubmit(form);
  };

  const applyPreset = (preset: (typeof SAMPLE_PRESETS)[number]) => {
    const next: TripFormState = {
      ...form,
      originText: preset.origin.label,
      originPoint: preset.origin,
      destinationText: preset.destination.label,
      destinationPoint: preset.destination,
      loadWeightLb: preset.loadWeightLb,
      sampleInterval: preset.interval,
    };
    onChange(next);
    onSubmit(next);
  };

  const loadNote =
    form.loadWeightLb > 40000
      ? "Heavy load: 35 mph wind → Severe, 45 mph → No Travel"
      : form.loadWeightLb > 30000
      ? "Mid-heavy load: 45 mph wind → No Travel"
      : "Standard load thresholds apply";

  return (
    <form className="trip-form" onSubmit={handleSubmit}>
      <LocationInput
        id="origin-input"
        label="Origin"
        placeholder="e.g. Chicago, IL"
        value={form.originText}
        onChange={(text, point) =>
          onChange({ ...form, originText: text, originPoint: point })
        }
      />

      <LocationInput
        id="destination-input"
        label="Destination"
        placeholder="e.g. Denver, CO"
        value={form.destinationText}
        onChange={(text, point) =>
          onChange({ ...form, destinationText: text, destinationPoint: point })
        }
      />

      <div className="form-row-2">
        <div className="field-group">
          <label className="field-label" htmlFor="departure-input">
            Departure
          </label>
          <input
            id="departure-input"
            type="datetime-local"
            className="text-input tabular"
            value={form.departureLocal}
            onChange={(e) => onChange({ ...form, departureLocal: e.target.value })}
            required
          />
        </div>

        <div className="field-group">
          <div className="field-label-row">
            <label className="field-label" htmlFor="load-weight-input">
              Load Weight
            </label>
            <span className="field-hint">lb</span>
          </div>
          <input
            id="load-weight-input"
            type="number"
            min={0}
            max={120000}
            step={1000}
            className="text-input tabular"
            value={form.loadWeightLb}
            onChange={(e) =>
              onChange({
                ...form,
                loadWeightLb: Math.max(0, Number(e.target.value) || 0),
              })
            }
            required
          />
        </div>
      </div>

      <span className="field-hint">{loadNote}</span>

      <div className="field-group">
        <div className="field-label-row">
          <span className="field-label">Checkpoint Sampling</span>
          <span className="field-hint">Weather checked at ETA</span>
        </div>
        <div className="segmented" role="radiogroup" aria-label="Checkpoint sampling interval">
          {([10, 25, 50] as SampleInterval[]).map((miles) => (
            <button
              key={miles}
              type="button"
              className={`segmented-btn tabular ${form.sampleInterval === miles ? "active" : ""}`}
              onClick={() => onChange({ ...form, sampleInterval: miles })}
            >
              Every {miles} mi
            </button>
          ))}
        </div>
      </div>

      <button
        id="analyze-routes-btn"
        type="submit"
        className="primary-btn"
        disabled={loading || !form.originText.trim() || !form.destinationText.trim()}
      >
        {loading ? (
          <>
            <Loader2 size={16} className="spin" />
            Analyzing 3 routes & weather...
          </>
        ) : (
          <>
            <Navigation size={15} />
            Compare Routes
          </>
        )}
      </button>

      <div className="preset-row" aria-label="Quick freight corridors">
        {SAMPLE_PRESETS.map((preset) => (
          <button
            key={preset.label}
            type="button"
            className="preset-chip"
            disabled={loading}
            onClick={() => applyPreset(preset)}
          >
            {preset.label}
          </button>
        ))}
      </div>
    </form>
  );
}
