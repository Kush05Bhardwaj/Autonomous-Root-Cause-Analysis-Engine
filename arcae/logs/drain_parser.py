"""Drain3 log template mining and per-service error spike scoring."""

from __future__ import annotations

from collections import Counter, defaultdict

import numpy as np
from drain3 import TemplateMiner
from drain3.template_miner_config import TemplateMinerConfig

from arcae.schemas import LogRecord


class DrainLogParser:
    """Clusters raw log messages into Drain3 templates and detects template spikes."""

    def __init__(self, sim_th: float = 0.4, depth: int = 4) -> None:
        cfg = TemplateMinerConfig()
        cfg.drain_sim_th = sim_th
        cfg.drain_depth = depth
        self.miner = TemplateMiner(config=cfg)

    def parse_message(self, message: str) -> tuple[str, str]:
        """Return (template_id, template_str) for a log line."""
        res = self.miner.add_log_message(message)
        cid = f"E{res['cluster_id']}"
        return cid, res["template_mined"]

    def compute_error_spikes(
        self,
        baseline_logs: list[LogRecord],
        window_logs: list[LogRecord],
    ) -> tuple[dict[str, float], dict[str, list[str]]]:
        """Return ({service: spike_score}, {service: top_spiking_templates})."""
        base_counts: dict[str, Counter[str]] = defaultdict(Counter)
        win_counts: dict[str, Counter[str]] = defaultdict(Counter)
        templates: dict[str, str] = {}

        for log in baseline_logs:
            cid, tpl = self.parse_message(log.message)
            templates[cid] = tpl
            if log.level.upper() in ("ERROR", "CRITICAL", "WARNING"):
                base_counts[log.service][cid] += 1

        for log in window_logs:
            cid, tpl = self.parse_message(log.message)
            templates[cid] = tpl
            if log.level.upper() in ("ERROR", "CRITICAL", "WARNING"):
                win_counts[log.service][cid] += 1

        spikes: dict[str, float] = {}
        top_templates: dict[str, list[str]] = {}
        services = set(base_counts) | set(win_counts)

        for svc in services:
            all_cids = set(base_counts[svc]) | set(win_counts[svc])
            if not all_cids:
                spikes[svc] = 0.0
                top_templates[svc] = []
                continue
            ratios = []
            scored: list[tuple[float, str]] = []
            for cid in all_cids:
                b = float(base_counts[svc][cid])
                w = float(win_counts[svc][cid])
                ratio = (w - b) / max(1.0, np.sqrt(b + 1.0))
                ratios.append(max(0.0, ratio))
                if w > b:
                    scored.append((ratio, f"{cid}: {templates[cid]}"))
            spikes[svc] = float(max(ratios)) if ratios else 0.0
            scored.sort(reverse=True)
            top_templates[svc] = [t for _, t in scored[:3]]

        return spikes, top_templates
