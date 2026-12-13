"use client";

import { useState } from "react";

const SERVICES = ["api-gateway", "auth", "order", "inventory", "payment"];
const FAULTS = ["latency", "error_rate", "cpu_stress", "dependency_timeout"];

export function ChaosControls({
  apiBase,
  onTriggered,
}: {
  apiBase: string;
  onTriggered: () => void;
}) {
  const [service, setService] = useState("inventory");
  const [fault, setFault] = useState("latency");
  const [busy, setBusy] = useState(false);

  async function inject() {
    setBusy(true);
    try {
      await fetch(`${apiBase}/api/chaos/inject`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ service, fault_type: fault, simulate_only: true }),
      });
      onTriggered();
    } finally {
      setBusy(false);
    }
  }

  return (
    <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
      <select
        value={service}
        onChange={(e) => setService(e.target.value)}
        style={{ padding: "6px 10px", borderRadius: 6, background: "#1e293b", color: "#f8fafc", border: "1px solid #334155" }}
      >
        {SERVICES.map((s) => (
          <option key={s} value={s}>{s}</option>
        ))}
      </select>
      <select
        value={fault}
        onChange={(e) => setFault(e.target.value)}
        style={{ padding: "6px 10px", borderRadius: 6, background: "#1e293b", color: "#f8fafc", border: "1px solid #334155" }}
      >
        {FAULTS.map((f) => (
          <option key={f} value={f}>{f}</option>
        ))}
      </select>
      <button
        onClick={inject}
        disabled={busy}
        style={{
          padding: "6px 14px",
          borderRadius: 6,
          background: "#dc2626",
          color: "#fff",
          border: "none",
          cursor: "pointer",
          fontWeight: 600,
        }}
      >
        {busy ? "Injecting..." : "Inject Fault"}
      </button>
    </div>
  );
}
