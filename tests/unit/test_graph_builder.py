from datetime import UTC, datetime

from arcae.graph.builder import build_dependency_graph
from arcae.schemas import ServiceAnomaly, SpanRecord


def test_build_dependency_graph_links_parent_child_spans() -> None:
    now = datetime.now(UTC)
    spans = [
        SpanRecord(trace_id="t1", span_id="s1", parent_span_id="", service="api-gateway", start_ts=now, duration_ms=50),
        SpanRecord(trace_id="t1", span_id="s2", parent_span_id="s1", service="order", start_ts=now, duration_ms=40),
        SpanRecord(trace_id="t1", span_id="s3", parent_span_id="s2", service="inventory", start_ts=now, duration_ms=30, status_code=500),
    ]
    anomalies = [ServiceAnomaly(service="inventory", timestamp=now, composite_score=5.0)]
    g = build_dependency_graph(spans, anomalies)

    assert g.has_edge("api-gateway", "order")
    assert g.has_edge("order", "inventory")
    assert g["order"]["inventory"]["edge_error_rate"] == 1.0
    assert g.nodes["inventory"]["anomaly_score"] == 5.0
