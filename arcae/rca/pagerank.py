"""Personalized PageRank root-cause localization baseline."""

from __future__ import annotations

import networkx as nx


def rank_pagerank(graph: nx.DiGraph, alpha: float = 0.85) -> list[tuple[str, float]]:
    """Rank services by root-cause probability using Personalized PageRank.

    Walks along caller -> callee edges weighted by edge error rate and callee
    anomaly score, with a personalization prior favoring anomalous nodes that
    exhibited earlier onset times.
    """
    nodes = list(graph.nodes())
    if not nodes:
        return []

    anomalous = [n for n in nodes if graph.nodes[n].get("anomaly_score", 0.0) > 0.0]
    if not anomalous:
        uniform = 1.0 / len(nodes)
        return [(n, uniform) for n in nodes]

    onsets = [graph.nodes[n].get("onset_ts", 0.0) for n in anomalous if graph.nodes[n].get("onset_ts", 0.0) > 0]
    min_onset = min(onsets) if onsets else 0.0
    max_onset = max(onsets) if onsets else 0.0
    span = max(1.0, max_onset - min_onset)

    personalization: dict[str, float] = {}
    for n in nodes:
        score = max(0.0, float(graph.nodes[n].get("anomaly_score", 0.0)))
        onset = float(graph.nodes[n].get("onset_ts", 0.0))
        # Earlier onset among anomalous nodes gets up to 1.5x boost
        earliness = 1.0 + 0.5 * (1.0 - (onset - min_onset) / span) if onset > 0 and score > 0 else 1.0
        personalization[n] = score * earliness

    total_p = sum(personalization.values())
    if total_p <= 0:
        personalization = {n: 1.0 / len(nodes) for n in nodes}
    else:
        personalization = {n: v / total_p for n, v in personalization.items()}

    weighted = nx.DiGraph()
    weighted.add_nodes_from(nodes)
    for u, v, data in graph.edges(data=True):
        callee_anom = max(0.05, float(graph.nodes[v].get("anomaly_score", 0.0)))
        edge_err = float(data.get("edge_error_rate", 0.0))
        weighted.add_edge(u, v, weight=callee_anom * (0.2 + edge_err))

    # Add small self-loop on sink nodes so PageRank probability doesn't leak
    for n in nodes:
        if weighted.out_degree(n) == 0:
            weighted.add_edge(n, n, weight=max(0.1, personalization[n]))

    scores = nx.pagerank(weighted, alpha=alpha, personalization=personalization, weight="weight")
    total = sum(scores.values()) or 1.0
    ranked = sorted(((n, float(s / total)) for n, s in scores.items()), key=lambda x: x[1], reverse=True)
    return ranked
