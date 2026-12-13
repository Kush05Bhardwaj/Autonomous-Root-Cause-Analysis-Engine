"""Telemetry loader for OTLP JSONL spans, Prometheus range queries, and DuckDB manifests."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import httpx

from arcae.schemas import SpanRecord


def load_otel_spans_jsonl(path: Path) -> list[SpanRecord]:
    """Parse OTel Collector file exporter JSONL spans into SpanRecord objects."""
    if not path.exists():
        return []
    spans: list[SpanRecord] = []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            raw = json.loads(line)
            for res_span in raw.get("resourceSpans", []):
                svc = "unknown"
                for attr in res_span.get("resource", {}).get("attributes", []):
                    if attr.get("key") == "service.name":
                        svc = attr.get("value", {}).get("stringValue", "unknown")
                for scope in res_span.get("scopeSpans", []):
                    for sp in scope.get("spans", []):
                        start_ns = int(sp.get("startTimeUnixNano", 0))
                        end_ns = int(sp.get("endTimeUnixNano", start_ns))
                        status = 500 if sp.get("status", {}).get("code") == 2 else 200
                        spans.append(
                            SpanRecord(
                                trace_id=sp.get("traceId", ""),
                                span_id=sp.get("spanId", ""),
                                parent_span_id=sp.get("parentSpanId", ""),
                                service=svc,
                                operation=sp.get("name", ""),
                                start_ts=datetime.fromtimestamp(start_ns / 1e9, tz=UTC),
                                duration_ms=(end_ns - start_ns) / 1e6,
                                status_code=status,
                            )
                        )
    return spans


def query_prometheus_instant(prom_url: str, promql: str) -> dict[str, float]:
    """Execute a Prometheus instant query and return {service: value}."""
    resp = httpx.get(f"{prom_url.rstrip('/')}/api/v1/query", params={"query": promql}, timeout=5.0)
    resp.raise_for_status()
    results: dict[str, float] = {}
    for item in resp.json().get("data", {}).get("result", []):
        svc = item.get("metric", {}).get("service") or item.get("metric", {}).get("job", "unknown")
        results[svc] = float(item["value"][1])
    return results


def load_manifests(db_path: Path) -> list[dict[str, object]]:
    """Read ground-truth fault manifests from DuckDB."""
    if not db_path.exists():
        return []
    con = duckdb.connect(str(db_path), read_only=True)
    tables = [r[0] for r in con.execute("SHOW TABLES").fetchall()]
    if "fault_manifests" not in tables:
        con.close()
        return []
    rows = con.execute(
        "SELECT episode_id, root_cause_service, fault_type, start_ts, end_ts FROM fault_manifests"
    ).fetchall()
    con.close()
    return [
        {
            "episode_id": r[0],
            "root_cause_service": r[1],
            "fault_type": r[2],
            "start_ts": r[3],
            "end_ts": r[4],
        }
        for r in rows
    ]
