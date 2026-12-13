"use client";

export interface RootCauseCandidate {
  service: string;
  score: number;
  rank: number;
  propagation_path: string[];
  evidence: string[];
}

export interface RCAResult {
  incident_id: string;
  detected_at: string;
  model_used: string;
  candidates: RootCauseCandidate[];
}

export function RootCausePanel({ incident }: { incident: RCAResult | null }) {
  if (!incident) {
    return <div style={{ color: "#9ca3af" }}>No active incidents detected.</div>;
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      <div style={{ fontSize: 13, color: "#94a3b8" }}>
        Incident <strong>#{incident.incident_id}</strong> · Model: <code>{incident.model_used}</code>
      </div>
      {incident.candidates.map((c) => (
        <div
          key={c.service}
          style={{
            padding: 12,
            borderRadius: 8,
            background: c.rank === 1 ? "#2b1215" : "#111827",
            border: c.rank === 1 ? "1px solid #ef4444" : "1px solid #1f2937",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", fontWeight: 700 }}>
            <span>
              #{c.rank} {c.service}
            </span>
            <span>{(c.score * 100).toFixed(1)}%</span>
          </div>
          <div style={{ fontSize: 12, color: "#cbd5e1", marginTop: 4 }}>
            Path: {c.propagation_path.join(" -> ")}
          </div>
          <ul style={{ fontSize: 12, color: "#94a3b8", marginTop: 6, paddingLeft: 16 }}>
            {c.evidence.map((ev, idx) => (
              <li key={idx}>{ev}</li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}
