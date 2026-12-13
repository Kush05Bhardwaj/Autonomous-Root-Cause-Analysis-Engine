"use client";

import { useCallback, useEffect, useState } from "react";
import { ChaosControls } from "@/components/ChaosControls";
import { RCAResult, RootCausePanel } from "@/components/RootCausePanel";
import { GraphEdgeData, GraphNodeData, ServiceGraph } from "@/components/ServiceGraph";

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8080";

export default function HomePage() {
  const [nodes, setNodes] = useState<GraphNodeData[]>([]);
  const [edges, setEdges] = useState<GraphEdgeData[]>([]);
  const [incident, setIncident] = useState<RCAResult | null>(null);

  const refresh = useCallback(async () => {
    const [gRes, iRes] = await Promise.all([
      fetch(`${API_BASE}/api/graph`),
      fetch(`${API_BASE}/api/incidents`),
    ]);
    if (gRes.ok) {
      const g = await gRes.json();
      setNodes(g.nodes ?? []);
      setEdges(g.edges ?? []);
    }
    if (iRes.ok) {
      const list = await iRes.json();
      setIncident(list[0] ?? null);
    }
  }, []);

  useEffect(() => {
    refresh();
    const wsUrl = API_BASE.replace(/^http/, "ws") + "/ws/live";
    const ws = new WebSocket(wsUrl);
    ws.onmessage = (ev) => {
      const msg = JSON.parse(ev.data);
      if (msg.graph) {
        setNodes(msg.graph.nodes ?? []);
        setEdges(msg.graph.edges ?? []);
      }
      if (msg.latest_incident) {
        setIncident(msg.latest_incident);
      }
    };
    return () => ws.close();
  }, [refresh]);

  const topCandidate = incident?.candidates?.[0];

  return (
    <main style={{ maxWidth: 1200, margin: "0 auto", padding: 24 }}>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 20, flexWrap: "wrap", gap: 12 }}>
        <div>
          <h1 style={{ fontSize: 22, fontWeight: 800 }}>ARCAE — Autonomous Root Cause Analysis</h1>
          <p style={{ fontSize: 13, color: "#94a3b8" }}>Live OTel Dependency Graph &amp; Fault Localization</p>
        </div>
        <ChaosControls apiBase={API_BASE} onTriggered={refresh} />
      </header>

      <div style={{ display: "grid", gridTemplateColumns: "2fr 1fr", gap: 20 }}>
        <ServiceGraph
          nodes={nodes}
          edges={edges}
          topRootCause={topCandidate?.service}
          propagationPath={topCandidate?.propagation_path ?? []}
        />
        <RootCausePanel incident={incident} />
      </div>
    </main>
  );
}
