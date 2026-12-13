"""Fault-injection benchmark runner comparing PageRank baseline vs. GATv2 GNN."""

from __future__ import annotations

import argparse
import json
import random
import time
from datetime import UTC, datetime, timedelta

import networkx as nx

from arcae.anomaly.detector import AnomalyDetector
from arcae.graph.builder import build_dependency_graph
from arcae.rca.gnn_model import RootCauseGAT, rank_gnn, train_gnn
from arcae.rca.pagerank import rank_pagerank
from arcae.schemas import MetricPoint, SpanRecord

TOPOLOGY_EDGES = [
    ("api-gateway", "auth"),
    ("api-gateway", "order"),
    ("order", "inventory"),
    ("order", "payment"),
]
SERVICES = ["api-gateway", "auth", "order", "inventory", "payment"]
FAULT_TYPES = ["latency", "error_rate", "cpu_stress", "dependency_timeout"]


def simulate_episode(
    root_cause: str, fault_type: str, seed: int = 0
) -> tuple[nx.DiGraph, str]:
    """Generate a realistic synthetic incident episode with cascading propagation."""
    rng = random.Random(seed)
    now = datetime.now(UTC)

    # Find upstream callers affected by root_cause (reverse BFS on caller->callee)
    base_g = nx.DiGraph(TOPOLOGY_EDGES)
    ancestors = nx.ancestors(base_g, root_cause)
    affected = {root_cause} | ancestors

    baseline: list[MetricPoint] = []
    window: list[MetricPoint] = []
    onset_times: dict[str, float] = {}

    for svc in SERVICES:
        for i in range(15):
            baseline.append(
                MetricPoint(
                    service=svc,
                    timestamp=now - timedelta(minutes=15 - i),
                    p95_latency_ms=25.0 + rng.gauss(0, 2.0),
                    error_rate=0.01 + abs(rng.gauss(0, 0.002)),
                    rps=100.0 + rng.gauss(0, 5.0),
                    cpu_pct=20.0 + rng.gauss(0, 2.0),
                )
            )

        is_root = svc == root_cause
        is_affected = svc in affected
        lat = 25.0 + rng.gauss(0, 2.0)
        err = 0.01
        cpu = 20.0 + rng.gauss(0, 2.0)
        rps = 100.0 + rng.gauss(0, 5.0)

        if is_root:
            onset_times[svc] = (now - timedelta(seconds=20)).timestamp()
            if fault_type in ("latency", "dependency_timeout"):
                lat += 450.0
            elif fault_type == "error_rate":
                err = 0.65
            elif fault_type == "cpu_stress":
                cpu = 95.0
                lat += 180.0
        elif is_affected:
            # Downstream caller fails slightly later and with attenuated symptoms
            onset_times[svc] = (now - timedelta(seconds=8)).timestamp()
            if fault_type in ("latency", "dependency_timeout"):
                lat += 220.0
            elif fault_type == "error_rate":
                err = 0.35
            elif fault_type == "cpu_stress":
                lat += 90.0
        else:
            onset_times[svc] = now.timestamp()

        window.append(
            MetricPoint(
                service=svc,
                timestamp=now,
                p95_latency_ms=lat,
                error_rate=err,
                rps=rps,
                cpu_pct=cpu,
            )
        )

    spans: list[SpanRecord] = []
    for idx, (u, v) in enumerate(TOPOLOGY_EDGES):
        root_id = f"sp-root-{idx}"
        child_id = f"sp-child-{idx}"
        status = 500 if (v in affected and fault_type == "error_rate") else 200
        spans.append(
            SpanRecord(
                trace_id=f"tr-{idx}",
                span_id=root_id,
                parent_span_id="",
                service=u,
                start_ts=now,
                duration_ms=50.0,
                status_code=status,
            )
        )
        spans.append(
            SpanRecord(
                trace_id=f"tr-{idx}",
                span_id=child_id,
                parent_span_id=root_id,
                service=v,
                start_ts=now,
                duration_ms=30.0,
                status_code=status,
            )
        )

    anomalies = AnomalyDetector().detect(baseline, window)
    graph = build_dependency_graph(spans, anomalies, onset_times=onset_times)
    return graph, root_cause


def compute_metrics(
    ranked_lists: list[tuple[list[tuple[str, float]], str]],
    latencies_ms: list[float],
) -> dict[str, float]:
    """Compute AC@1, AC@3, AC@5, Avg@5, MRR, and mean latency."""
    n = max(1, len(ranked_lists))
    ac1 = ac3 = ac5 = mrr = 0.0
    for ranked, truth in ranked_lists:
        names = [svc for svc, _ in ranked]
        if truth in names[:1]:
            ac1 += 1
        if truth in names[:3]:
            ac3 += 1
        if truth in names[:5]:
            ac5 += 1
        if truth in names:
            mrr += 1.0 / (names.index(truth) + 1)

    return {
        "AC@1": round(ac1 / n, 3),
        "AC@3": round(ac3 / n, 3),
        "AC@5": round(ac5 / n, 3),
        "Avg@5": round(((ac1 + ac3 + ac5) / 3.0) / n, 3),
        "MRR": round(mrr / n, 3),
        "latency_ms": round(sum(latencies_ms) / max(1, len(latencies_ms)), 2),
    }


def run_benchmark(episodes: int = 30, seed: int = 42) -> dict[str, dict[str, float]]:
    """Train GATv2 on a split of episodes and benchmark vs. PageRank baseline."""
    rng = random.Random(seed)
    all_eps = [
        simulate_episode(rng.choice(SERVICES), rng.choice(FAULT_TYPES), seed=seed + i)
        for i in range(episodes + 20)
    ]
    train_eps, eval_eps = all_eps[:20], all_eps[20:]

    gnn_model: RootCauseGAT = train_gnn(train_eps, epochs=35)

    pr_preds, pr_lat = [], []
    gnn_preds, gnn_lat = [], []
    for graph, truth in eval_eps:
        t0 = time.perf_counter()
        pr_preds.append((rank_pagerank(graph), truth))
        pr_lat.append((time.perf_counter() - t0) * 1000.0)

        t1 = time.perf_counter()
        gnn_preds.append((rank_gnn(graph, gnn_model), truth))
        gnn_lat.append((time.perf_counter() - t1) * 1000.0)

    return {
        "pagerank": compute_metrics(pr_preds, pr_lat),
        "gatv2": compute_metrics(gnn_preds, gnn_lat),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="ARCAE Benchmark Runner")
    parser.add_argument("--episodes", type=int, default=30)
    args = parser.parse_args()
    results = run_benchmark(episodes=args.episodes)
    print(json.dumps(results, indent=2))
