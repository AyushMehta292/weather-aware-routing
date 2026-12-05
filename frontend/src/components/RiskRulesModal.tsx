import { X } from "lucide-react";

interface RiskRulesModalProps {
  open: boolean;
  onClose: () => void;
}

export default function RiskRulesModal({ open, onClose }: RiskRulesModalProps) {
  if (!open) return null;

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="Weather Risk Rules" onClick={onClose}>
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <h3>Weather Risk &amp; Load Rules</h3>
          <button type="button" className="icon-close-btn" onClick={onClose} aria-label="Close">
            <X size={16} />
          </button>
        </div>

        <table className="rules-table tabular">
          <thead>
            <tr>
              <th>Condition</th>
              <th>Low</th>
              <th>Moderate</th>
              <th>High</th>
              <th>Severe</th>
              <th>No Travel</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>Wind (mph)</td>
              <td>&lt;25</td>
              <td>25–34</td>
              <td>35–44</td>
              <td>45–54</td>
              <td>&ge;55</td>
            </tr>
            <tr>
              <td>Rain (in/hr)</td>
              <td>&lt;0.10</td>
              <td>0.10–0.25</td>
              <td>0.25–0.50</td>
              <td>0.50–1.00</td>
              <td>&gt;1.00</td>
            </tr>
            <tr>
              <td>Snow (in/hr)</td>
              <td>&lt;0.5</td>
              <td>0.5–1.0</td>
              <td>1.0–2.0</td>
              <td>2.0–3.0</td>
              <td>&gt;3.0</td>
            </tr>
          </tbody>
        </table>

        <div className="rules-section">
          <h4>Load Weight Escalations</h4>
          <ul>
            <li><strong>&ge;55 mph</strong> wind &rarr; <strong>No Travel</strong> for any load.</li>
            <li><strong>45–54 mph</strong> wind + <strong>&gt;30,000 lb</strong> &rarr; escalated to <strong>No Travel</strong>.</li>
            <li><strong>35–44 mph</strong> wind + <strong>&gt;40,000 lb</strong> &rarr; escalated to <strong>Severe</strong>.</li>
          </ul>
        </div>

        <div className="rules-section">
          <h4>Route Recommendation Priority</h4>
          <ol>
            <li>Fewest No Travel &amp; Severe miles</li>
            <li>Fewest High-risk miles</li>
            <li>Lowest distance-weighted average risk</li>
            <li>Shortest total travel time</li>
          </ol>
        </div>
      </div>
    </div>
  );
}
