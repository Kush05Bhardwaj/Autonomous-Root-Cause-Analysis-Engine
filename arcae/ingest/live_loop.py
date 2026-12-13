"""Live telemetry poller reading OTel JSONL spans and Prometheus golden signals."""

from __future__ import annotations

import math
from collections import deque
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import networkx as nx

from arcae.anomaly.detector import AnomalyDetector
from arcae.graph.builder import build_dependency_graph
from arcae.ingest.loader import load_otel_spans_jsonl, query_prometheus_instant
from arcae.schemas import MetricPoint

PROM_QUERIES = {
    "p95_latency_ms": 'histogram_quantile(0.95, sum by (service, le) (rate(http_request_duration_seconds_bucket[1m]))) * 1000',
    "error_rate": 'sum by (service) (rate(http_requests_total{status=~"5.."}[1m])) / clamp_min(sum by (service) (rate(http_requests_total[1m])), 1e-6)',
    "rps": "sum by (service) (rate(http_requests_total[1m]))",
}


class LiveTelemetryPoller:
    """Maintains a rolling metric baseline and builds live dependency graphs."""

    def __init__(
        self,
        spans_path: Path,
        prometheus_url: str,
        window_seconds: int = 120,
    ) -> None:
        self.spans_path = spans_path
        self.prometheus_url = prometheus_url
        self.window_seconds = window_seconds
        self.history: deque[MetricPoint] = deque(maxlen=300)
        self.detector = AnomalyDetector()

    def poll_once(self) -> nx.DiGraph | None:
        """Fetch latest OTel spans and Prometheus metrics; return live graph or None."""
        now = datetime.now(UTC)
        cutoff = now - timedelta(seconds=self.window_seconds)
        all_spans = load_otel_spans_jsonl(self.spans_path)
        recent_spans = [s for s in all_spans if s.start_ts >= cutoff]
        if not recent_spans:
            return None

        metrics_by_svc: dict[str, dict[str, float]] = {}
        try:
            for key, promql in PROM_QUERIES.items():
                for svc, val in query_prometheus_instant(self.prometheus_url, promql).items():
                    metrics_by_svc.setdefault(svc, {})[key] = 0.0 if math.isnan(val) else val
        except httpx.HTTPError:
            return None

        if not metrics_by_svc:
            return None

        current_pts = [
            MetricPoint(
                service=svc,
                timestamp=now,
                p95_latency_ms=vals.get("p95_latency_ms", 0.0),
                error_rate=vals.get("error_rate", 0.0),
                rps=vals.get("rps", 0.0),
            )
            for svc, vals in metrics_by_svc.items()
        ]
        baseline_pts = list(self.history)
        self.history.extend(current_pts)

        anomalies = self.detector.detect(baseline_pts, current_pts)
        return build_dependency_graph(recent_spans, anomalies)
