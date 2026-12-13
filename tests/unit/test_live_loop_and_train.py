import json
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

from arcae.ingest.live_loop import LiveTelemetryPoller
from arcae.rca.train import train_and_save


def test_train_and_finetune_checkpoint(tmp_path: Path) -> None:
    ckpt = tmp_path / "gatv2.pt"
    res1 = train_and_save(episodes_count=5, epochs=3, output_path=ckpt, seed=1)
    assert ckpt.exists()
    assert res1["resumed_from"] is None

    res2 = train_and_save(episodes_count=5, epochs=2, lr=1e-3, resume_path=ckpt, output_path=ckpt, seed=2)
    assert res2["resumed_from"] == str(ckpt)


def test_live_poller_builds_graph_from_jsonl_and_prom(tmp_path: Path) -> None:
    spans_file = tmp_path / "otel-spans.jsonl"
    now_ns = int(datetime.now(UTC).timestamp() * 1e9)
    span_payload = {
        "resourceSpans": [
            {
                "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "api-gateway"}}]},
                "scopeSpans": [{"spans": [{"traceId": "t1", "spanId": "s1", "parentSpanId": "", "name": "GET /", "startTimeUnixNano": str(now_ns), "endTimeUnixNano": str(now_ns + 5_000_000), "status": {"code": 1}}]}],
            },
            {
                "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "order"}}]},
                "scopeSpans": [{"spans": [{"traceId": "t1", "spanId": "s2", "parentSpanId": "s1", "name": "GET /create", "startTimeUnixNano": str(now_ns), "endTimeUnixNano": str(now_ns + 4_000_000), "status": {"code": 2}}]}],
            },
        ]
    }
    spans_file.write_text(json.dumps(span_payload) + "\n", encoding="utf-8")

    poller = LiveTelemetryPoller(spans_file, "http://prometheus:9090")
    fake_prom = {"api-gateway": 30.0, "order": 150.0}
    with patch("arcae.ingest.live_loop.query_prometheus_instant", return_value=fake_prom):
        graph = poller.poll_once()

    assert graph is not None
    assert graph.has_edge("api-gateway", "order")
    assert "order" in graph.nodes
