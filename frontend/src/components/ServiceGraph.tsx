"use client";

import { Background, Controls, Edge, Node, ReactFlow } from "@xyflow/react";

export interface GraphNodeData {
  id: string;
  anomaly_score: number;
  p95_latency_z: number;
  error_rate_z: number;
}

export interface GraphEdgeData {
  source: string;
  target: string;
  call_count: number;
  edge_error_rate: number;
}

const POSITIONS: Record<string, { x: number; y: number }> = {
  "api-gateway": { x: 240, y: 20 },
  auth: { x: 60, y: 150 },
  order: { x: 380, y: 150 },
  inventory: { x: 240, y: 290 },
  payment: { x: 500, y: 290 },
};

export function ServiceGraph({
  nodes,
  edges,
  topRootCause,
  propagationPath,
}: {
  nodes: GraphNodeData[];
  edges: GraphEdgeData[];
  topRootCause?: string;
  propagationPath: string[];
}) {
  const pathPairs = new Set(
    propagationPath.slice(0, -1).map((svc, idx) => `${svc}->${propagationPath[idx + 1]}`)
  );

  const rfNodes: Node[] = nodes.map((n, i) => {
    const isRoot = n.id === topRootCause;
    const isAnomalous = n.anomaly_score >= 2.5;
    const border = isRoot ? "2px solid #ef4444" : isAnomalous ? "2px solid #f59e0b" : "1px solid #334155";
    const bg = isRoot ? "#450a0a" : isAnomalous ? "#451a03" : "#111827";

    return {
      id: n.id,
      position: POSITIONS[n.id] ?? { x: (i % 3) * 200, y: Math.floor(i / 3) * 140 },
      data: {
        label: (
          <div style={{ textAlign: "center", fontSize: 12 }}>
            <div style={{ fontWeight: 700, color: "#f9fafb" }}>{n.id}</div>
            <div style={{ color: "#9ca3af", marginTop: 2 }}>
              anom: {n.anomaly_score.toFixed(2)} | lat: {n.p95_latency_z.toFixed(1)}σ
            </div>
          </div>
        ),
      },
      style: {
        background: bg,
        border,
        borderRadius: 8,
        padding: 10,
        minWidth: 165,
      },
    };
  });

  const rfEdges: Edge[] = edges.map((e) => {
    const onPath = pathPairs.has(`${e.source}->${e.target}`);
    return {
      id: `${e.source}-${e.target}`,
      source: e.source,
      target: e.target,
      animated: onPath || e.edge_error_rate > 0.1,
      label: e.edge_error_rate > 0 ? `err ${(e.edge_error_rate * 100).toFixed(0)}%` : undefined,
      style: {
        stroke: onPath ? "#ef4444" : "#64748b",
        strokeWidth: onPath ? 2.5 : 1.5,
      },
    };
  });

  return (
    <div style={{ height: 420, background: "#0f172a", borderRadius: 10, border: "1px solid #1e293b" }}>
      <ReactFlow nodes={rfNodes} edges={rfEdges} fitView>
        <Background color="#1e293b" gap={16} />
        <Controls />
      </ReactFlow>
    </div>
  );
}
