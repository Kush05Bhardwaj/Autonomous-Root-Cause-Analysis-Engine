"""Unified RCA interface supporting PageRank baseline and GATv2 GNN ranker."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path

import networkx as nx

from arcae.explain.explainer import build_candidate_explanation
from arcae.rca.pagerank import rank_pagerank
from arcae.schemas import RCAResult


def analyze_graph(
    graph: nx.DiGraph,
    model: str = "pagerank",
    top_k: int = 5,
    log_templates: dict[str, list[str]] | None = None,
    gnn_model=None,
    checkpoint_path: Path | None = None,
) -> RCAResult:
    """Run RCA on an annotated dependency graph and return top-K explained candidates."""
    if model == "gnn":
        import torch

        from arcae.rca.gnn_model import RootCauseGAT, rank_gnn

        if gnn_model is None:
            gnn_model = RootCauseGAT()
            if checkpoint_path and checkpoint_path.exists():
                gnn_model.load_state_dict(torch.load(checkpoint_path, weights_only=True))
        ranked = rank_gnn(graph, gnn_model)
    else:
        ranked = rank_pagerank(graph)

    candidates = [
        build_candidate_explanation(graph, svc, score, idx + 1, log_templates=log_templates)
        for idx, (svc, score) in enumerate(ranked[:top_k])
    ]

    return RCAResult(
        incident_id=str(uuid.uuid4())[:8],
        detected_at=datetime.now(UTC),
        model_used=model,
        candidates=candidates,
    )
