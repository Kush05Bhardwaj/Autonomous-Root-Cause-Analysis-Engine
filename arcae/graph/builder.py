"""Constructs a directed service dependency graph from OTel spans and anomalies."""

from __future__ import annotations

from collections import defaultdict

import networkx as nx

from arcae.schemas import ServiceAnomaly, SpanRecord


def build_dependency_graph(
    spans: list[SpanRecord],
    anomalies: list[ServiceAnomaly],
    onset_times: dict[str, float] | None = None,
) -> nx.DiGraph:
    """Build a caller -> callee DiGraph annotated with anomaly and edge metrics."""
    graph = nx.DiGraph()
    anomaly_map = {a.service: a for a in anomalies}
    onset_times = onset_times or {}

    span_by_id = {s.span_id: s for s in spans if s.span_id}
    services = {s.service for s in spans} | set(anomaly_map)

    for svc in sorted(services):
        anom = anomaly_map.get(svc)
        z = anom.metric_zscores if anom else {}
        graph.add_node(
            svc,
            anomaly_score=anom.composite_score if anom else 0.0,
            p95_latency_z=float(z.get("p95_latency_ms", 0.0)),
            error_rate_z=float(z.get("error_rate", 0.0)),
            rps_z=float(z.get("rps", 0.0)),
            cpu_z=float(z.get("cpu_pct", 0.0)),
            iforest_score=anom.iforest_score if anom else 0.0,
            log_error_spike=anom.log_error_spike if anom else 0.0,
            onset_ts=float(onset_times.get(svc, anom.timestamp.timestamp() if anom else 0.0)),
        )

    edge_stats: dict[tuple[str, str], dict[str, float]] = defaultdict(
        lambda: {"calls": 0.0, "errors": 0.0, "duration_sum": 0.0}
    )
    for sp in spans:
        parent = span_by_id.get(sp.parent_span_id)
        if parent and parent.service != sp.service:
            st = edge_stats[(parent.service, sp.service)]
            st["calls"] += 1.0
            st["duration_sum"] += sp.duration_ms
            if sp.status_code >= 500:
                st["errors"] += 1.0

    for (caller, callee), st in edge_stats.items():
        calls = max(1.0, st["calls"])
        graph.add_edge(
            caller,
            callee,
            call_count=int(st["calls"]),
            edge_error_rate=st["errors"] / calls,
            avg_duration_ms=st["duration_sum"] / calls,
        )

    return graph
