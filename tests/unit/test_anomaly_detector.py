from datetime import UTC, datetime, timedelta

from arcae.anomaly.detector import AnomalyDetector
from arcae.schemas import MetricPoint


def test_anomaly_detector_flags_latency_spike() -> None:
    now = datetime.now(UTC)
    baseline = [
        MetricPoint(
            service="payment",
            timestamp=now - timedelta(minutes=15 - i),
            p95_latency_ms=20.0 + (i % 3),
            error_rate=0.01,
            rps=100.0,
            cpu_pct=25.0,
        )
        for i in range(15)
    ]
    window = [
        MetricPoint(
            service="payment",
            timestamp=now,
            p95_latency_ms=500.0,
            error_rate=0.01,
            rps=100.0,
            cpu_pct=25.0,
        )
    ]
    anomalies = AnomalyDetector().detect(baseline, window, log_spikes={"payment": 2.0})
    assert len(anomalies) == 1
    assert anomalies[0].metric_zscores["p95_latency_ms"] > 3.5
    assert anomalies[0].composite_score > 2.5
