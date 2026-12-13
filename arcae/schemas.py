"""Core typed data contracts shared across ingestion, ML, and API."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class SpanRecord(BaseModel):
    trace_id: str
    span_id: str
    parent_span_id: str = ""
    service: str
    operation: str = ""
    start_ts: datetime
    duration_ms: float
    status_code: int = 200


class MetricPoint(BaseModel):
    service: str
    timestamp: datetime
    p95_latency_ms: float
    error_rate: float
    rps: float
    cpu_pct: float = 0.0


class LogRecord(BaseModel):
    service: str
    timestamp: datetime
    level: str = "INFO"
    message: str
    trace_id: str = ""


class ServiceAnomaly(BaseModel):
    service: str
    timestamp: datetime
    metric_zscores: dict[str, float] = Field(default_factory=dict)
    iforest_score: float = 0.0
    log_error_spike: float = 0.0
    composite_score: float = 0.0


class RootCauseCandidate(BaseModel):
    service: str
    score: float
    rank: int
    propagation_path: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)


class RCAResult(BaseModel):
    incident_id: str
    detected_at: datetime
    model_used: str
    candidates: list[RootCauseCandidate] = Field(default_factory=list)
