"""Multi-signal anomaly detection using Robust MAD Z-Score and Isolation Forest."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime

import numpy as np
from sklearn.ensemble import IsolationForest

from arcae.schemas import MetricPoint, ServiceAnomaly

METRICS = ("p95_latency_ms", "error_rate", "rps", "cpu_pct")


def robust_zscore(values: np.ndarray, current: float) -> float:
    """Compute modified Z-score using Median Absolute Deviation (MAD)."""
    if len(values) < 2:
        return 0.0
    med = float(np.median(values))
    mad = float(np.median(np.abs(values - med)))
    scale = 1.4826 * mad if mad > 1e-6 else float(np.std(values))
    if scale < 1e-6:
        return 0.0 if abs(current - med) < 1e-6 else 5.0 * np.sign(current - med)
    return float((current - med) / scale)


class AnomalyDetector:
    """Combines per-metric MAD Z-scores, Isolation Forest, and log error spikes."""

    def __init__(self, z_threshold: float = 3.5, contamination: float = 0.05) -> None:
        self.z_threshold = z_threshold
        self.contamination = contamination

    @staticmethod
    def _to_matrix(points: list[MetricPoint]) -> np.ndarray:
        return np.array([[getattr(p, m) for m in METRICS] for p in points], dtype=float)

    def detect(
        self,
        baseline: list[MetricPoint],
        current_window: list[MetricPoint],
        log_spikes: dict[str, float] | None = None,
    ) -> list[ServiceAnomaly]:
        """Score each service in current_window against baseline metrics."""
        log_spikes = log_spikes or {}
        base_by_svc: dict[str, list[MetricPoint]] = defaultdict(list)
        curr_by_svc: dict[str, list[MetricPoint]] = defaultdict(list)
        for p in baseline:
            base_by_svc[p.service].append(p)
        for p in current_window:
            curr_by_svc[p.service].append(p)

        anomalies: list[ServiceAnomaly] = []
        for svc, curr_pts in curr_by_svc.items():
            curr_pts_sorted = sorted(curr_pts, key=lambda x: x.timestamp)
            latest = curr_pts_sorted[-1]
            base_pts = base_by_svc.get(svc, [])

            zscores: dict[str, float] = {}
            if base_pts:
                base_mat = self._to_matrix(base_pts)
                curr_mat = self._to_matrix(curr_pts_sorted)
                for idx, name in enumerate(METRICS):
                    curr_val = float(np.mean(curr_mat[:, idx]))
                    zscores[name] = robust_zscore(base_mat[:, idx], curr_val)
            else:
                zscores = {m: 0.0 for m in METRICS}

            iforest_score = 0.0
            if len(base_pts) >= 10:
                iso = IsolationForest(
                    contamination=self.contamination, random_state=42, n_estimators=50
                )
                iso.fit(self._to_matrix(base_pts))
                raw_score = float(-iso.decision_function(self._to_matrix(curr_pts_sorted)).mean())
                iforest_score = max(0.0, raw_score)

            max_z = max((abs(v) for v in zscores.values()), default=0.0)
            log_spike = float(log_spikes.get(svc, 0.0))
            composite = float(0.6 * max_z + 2.5 * iforest_score + 0.4 * log_spike)

            anomalies.append(
                ServiceAnomaly(
                    service=svc,
                    timestamp=latest.timestamp or datetime.now(UTC),
                    metric_zscores=zscores,
                    iforest_score=iforest_score,
                    log_error_spike=log_spike,
                    composite_score=composite,
                )
            )

        anomalies.sort(key=lambda a: a.composite_score, reverse=True)
        return anomalies
