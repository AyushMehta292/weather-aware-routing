import { useCallback, useMemo, useState } from "react";
import { ShieldAlert, Truck } from "lucide-react";
import { analyzeRoutes } from "./api";
import CheckpointTable from "./components/CheckpointTable";
import HeatmapControls from "./components/HeatmapControls";
import MapView from "./components/MapView";
import RiskRulesModal from "./components/RiskRulesModal";
import RouteCard from "./components/RouteCard";
import TripForm, { type TripFormState } from "./components/TripForm";
import type { AnalyzeResponse, Checkpoint, HeatmapMetric } from "./types";
import { defaultDepartureDate, toLocalDateTimeInputValue } from "./utils/format";

export default function App() {
  const [form, setForm] = useState<TripFormState>({
    originText: "Chicago, IL",
    originPoint: { label: "Chicago, IL", lat: 41.8781, lon: -87.6298 },
    destinationText: "Denver, CO",
    destinationPoint: { label: "Denver, CO", lat: 39.7392, lon: -104.9903 },
    departureLocal: toLocalDateTimeInputValue(defaultDepartureDate()),
    loadWeightLb: 45000,
    sampleInterval: 25,
  });

  const [analysis, setAnalysis] = useState<AnalyzeResponse | null>(null);
  const [selectedRouteId, setSelectedRouteId] = useState<string | null>(null);
  const [focusedCheckpoint, setFocusedCheckpoint] = useState<Checkpoint | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [rulesOpen, setRulesOpen] = useState(false);

  // Corridor heatmap controls
  const [heatmapVisible, setHeatmapVisible] = useState(true);
  const [heatmapHour, setHeatmapHour] = useState(0);
  const [heatmapMetric, setHeatmapMetric] = useState<HeatmapMetric>("risk");
  const [playing, setPlaying] = useState(false);

  const handleAnalyze = useCallback(async (currentForm: TripFormState) => {
    setLoading(true);
    setError(null);
    setPlaying(false);
    setFocusedCheckpoint(null);

    try {
      const departureIso = currentForm.departureLocal
        ? new Date(currentForm.departureLocal).toISOString()
        : new Date().toISOString();

      const res = await analyzeRoutes({
        origin: currentForm.originPoint ?? currentForm.originText,
        destination: currentForm.destinationPoint ?? currentForm.destinationText,
        departure_time: departureIso,
        load_weight_lb: currentForm.loadWeightLb,
        sample_interval_miles: currentForm.sampleInterval,
      });

      setAnalysis(res);
      setSelectedRouteId(res.recommended_route_id ?? res.routes[0]?.id ?? null);
      setHeatmapHour(0);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to analyze routes.");
    } finally {
      setLoading(false);
    }
  }, []);

  const selectedRoute = useMemo(() => {
    if (!analysis) return null;
    return (
      analysis.routes.find((r) => r.id === selectedRouteId) ??
      analysis.routes[0] ??
      null
    );
  }, [analysis, selectedRouteId]);

  const handleChangeHour = useCallback((hour: number) => {
    setHeatmapHour(hour);
  }, []);

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <header className="sidebar-header">
          <div className="brand-group">
            <span className="brand-mark" aria-hidden="true">
              <Truck size={17} />
            </span>
            <div>
              <h1 className="brand-title">RouteGuard</h1>
              <p className="brand-subtitle">Weather-Aware Truck Routing</p>
            </div>
          </div>
          <button
            type="button"
            className="header-rules-btn"
            onClick={() => setRulesOpen(true)}
          >
            <ShieldAlert size={13} />
            Rules
          </button>
        </header>

        <div className="sidebar-body">
          <TripForm
            form={form}
            loading={loading}
            onChange={setForm}
            onSubmit={handleAnalyze}
          />

          {error && (
            <div className="error-banner" role="alert">
              {error}
            </div>
          )}

          {analysis && analysis.routes.length > 0 && (
            <>
              <div className="section-heading">
                <h2>Route Options ({analysis.routes.length})</h2>
                <span className="field-hint tabular">
                  {analysis.load_weight_lb.toLocaleString()} lb · {analysis.sample_interval_miles} mi
                </span>
              </div>

              <div className="route-list">
                {analysis.routes.map((route) => (
                  <RouteCard
                    key={route.id}
                    route={route}
                    selected={route.id === selectedRoute?.id}
                    onSelect={() => {
                      setSelectedRouteId(route.id);
                      setFocusedCheckpoint(null);
                    }}
                  />
                ))}
              </div>

              {selectedRoute && (
                <CheckpointTable
                  routeName={selectedRoute.name}
                  checkpoints={selectedRoute.checkpoints}
                  onFocusCheckpoint={setFocusedCheckpoint}
                />
              )}
            </>
          )}
        </div>
      </aside>

      <main className="map-stage">
        {!analysis && !loading && (
          <div className="map-empty-hint">
            Enter a freight corridor or click a preset on the left to compare 3 weather-checked routes.
          </div>
        )}

        <MapView
          origin={analysis?.origin ?? null}
          destination={analysis?.destination ?? null}
          routes={analysis?.routes ?? []}
          selectedRouteId={selectedRoute?.id ?? null}
          focusedCheckpoint={focusedCheckpoint}
          heatmap={analysis?.heatmap ?? null}
          heatmapVisible={heatmapVisible}
          heatmapHour={heatmapHour}
          heatmapMetric={heatmapMetric}
          onSelectRoute={(id) => {
            setSelectedRouteId(id);
            setFocusedCheckpoint(null);
          }}
        />

        {analysis && analysis.heatmap.hours.length > 0 && (
          <HeatmapControls
            heatmap={analysis.heatmap}
            visible={heatmapVisible}
            hourIndex={heatmapHour}
            metric={heatmapMetric}
            playing={playing}
            onToggleVisible={setHeatmapVisible}
            onChangeHour={handleChangeHour}
            onChangeMetric={setHeatmapMetric}
            onTogglePlay={() => setPlaying((p) => !p)}
          />
        )}
      </main>

      <RiskRulesModal open={rulesOpen} onClose={() => setRulesOpen(false)} />
    </div>
  );
}
