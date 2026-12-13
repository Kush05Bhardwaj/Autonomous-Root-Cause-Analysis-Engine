"""Converts NetworkX incident graphs into topology-invariant PyG Data objects."""

from __future__ import annotations

import networkx as nx
import numpy as np
import torch
from torch_geometric.data import Data

NODE_FEATURES = 9


def graph_to_pyg(graph: nx.DiGraph, target_service: str | None = None) -> tuple[Data, list[str]]:
    """Convert an annotated NetworkX DiGraph into a PyTorch Geometric Data object.

    Uses strictly topology-invariant node features so the GNN generalizes across
    different service graphs.
    """
    nodes = sorted(graph.nodes())
    idx_map = {n: i for i, n in enumerate(nodes)}

    onsets = [
        float(graph.nodes[n].get("onset_ts", 0.0))
        for n in nodes
        if float(graph.nodes[n].get("anomaly_score", 0.0)) > 0.0
        and float(graph.nodes[n].get("onset_ts", 0.0)) > 0.0
    ]
    min_onset = min(onsets) if onsets else 0.0
    span = max(1.0, (max(onsets) - min_onset) if onsets else 1.0)

    x_rows: list[list[float]] = []
    for n in nodes:
        d = graph.nodes[n]
        onset = float(d.get("onset_ts", 0.0))
        rel_onset = (onset - min_onset) / span if onset > 0 and min_onset > 0 else 1.0
        x_rows.append(
            [
                float(np.clip(d.get("p95_latency_z", 0.0), -10.0, 20.0)),
                float(np.clip(d.get("error_rate_z", 0.0), -10.0, 20.0)),
                float(np.clip(d.get("rps_z", 0.0), -10.0, 20.0)),
                float(np.clip(d.get("cpu_z", 0.0), -10.0, 20.0)),
                float(d.get("iforest_score", 0.0)),
                float(d.get("log_error_spike", 0.0)),
                float(rel_onset),
                float(graph.in_degree(n)) / max(1, len(nodes)),
                float(graph.out_degree(n)) / max(1, len(nodes)),
            ]
        )

    x = torch.tensor(x_rows, dtype=torch.float32)
    x = torch.nan_to_num(x, nan=0.0, posinf=20.0, neginf=-10.0)

    src_idx, dst_idx, e_attrs = [], [], []
    for u, v, ed in graph.edges(data=True):
        # Include reverse edge message passing (callee -> caller and caller -> callee)
        src_idx.append(idx_map[u])
        dst_idx.append(idx_map[v])
        e_attrs.append(
            [
                float(np.log1p(ed.get("call_count", 1))),
                float(ed.get("edge_error_rate", 0.0)),
                float(np.log1p(max(0.0, ed.get("avg_duration_ms", 0.0)))),
            ]
        )

    if src_idx:
        edge_index = torch.tensor([src_idx, dst_idx], dtype=torch.long)
        edge_attr = torch.tensor(e_attrs, dtype=torch.float32)
    else:
        edge_index = torch.empty((2, 0), dtype=torch.long)
        edge_attr = torch.empty((0, 3), dtype=torch.float32)

    y = torch.tensor([idx_map[target_service]], dtype=torch.long) if target_service in idx_map else None
    data = Data(x=x, edge_index=edge_index, edge_attr=edge_attr, y=y)
    return data, nodes
