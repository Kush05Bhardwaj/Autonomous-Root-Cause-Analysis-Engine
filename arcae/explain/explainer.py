"""Generates human-readable evidence and propagation paths for RCA candidates."""

from __future__ import annotations

import networkx as nx

from arcae.schemas import RootCauseCandidate


def build_candidate_explanation(
    graph: nx.DiGraph,
    service: str,
    score: float,
    rank: int,
    log_templates: dict[str, list[str]] | None = None,
) -> RootCauseCandidate:
    """Extract anomalous signals, lead time, log templates, and propagation path."""
    d = graph.nodes.get(service, {})
    evidence: list[str] = []

    for key, label in [
        ("p95_latency_z", "p95 latency"),
        ("error_rate_z", "error rate"),
        ("cpu_z", "CPU"),
    ]:
        val = float(d.get(key, 0.0))
        if abs(val) >= 2.0:
            evidence.append(f"{label} {val:+.1f}σ vs baseline")

    if float(d.get("log_error_spike", 0.0)) > 0.5:
        evidence.append(f"log error spike {float(d['log_error_spike']):.1f}")

    for tpl in (log_templates or {}).get(service, [])[:2]:
        evidence.append(f"log template {tpl}")

    if not evidence:
        evidence.append(f"graph centrality & composite anomaly={float(d.get('anomaly_score', 0.0)):.2f}")

    # Propagation path: trace from entrypoints (in_degree == 0) down to candidate
    path = [service]
    entries = [n for n in graph.nodes() if graph.in_degree(n) == 0 and n != service]
    for entry in entries:
        if nx.has_path(graph, entry, service):
            path = nx.shortest_path(graph, entry, service)
            break

    return RootCauseCandidate(
        service=service,
        score=round(score, 4),
        rank=rank,
        propagation_path=path,
        evidence=evidence,
    )
