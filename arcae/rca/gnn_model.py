"""2-layer GATv2Conv Graph Neural Network for root-cause node ranking."""

from __future__ import annotations

from pathlib import Path

import networkx as nx
import torch
import torch.nn.functional as F
from torch import nn
from torch_geometric.data import Data
from torch_geometric.nn import GATv2Conv

from arcae.rca.dataset import NODE_FEATURES, graph_to_pyg


class RootCauseGAT(nn.Module):
    """2-layer GATv2Conv node scorer outputting unnormalized logits per node."""

    def __init__(self, in_channels: int = NODE_FEATURES, hidden: int = 32, heads: int = 2) -> None:
        super().__init__()
        self.conv1 = GATv2Conv(in_channels, hidden, heads=heads, edge_dim=3, add_self_loops=True)
        self.conv2 = GATv2Conv(hidden * heads, hidden, heads=1, edge_dim=3, add_self_loops=True)
        self.skip = nn.Linear(in_channels, hidden)
        self.head = nn.Linear(hidden, 1)

    def forward(self, data: Data) -> torch.Tensor:
        x, edge_index, edge_attr = data.x, data.edge_index, data.edge_attr
        h = F.elu(self.conv1(x, edge_index, edge_attr=edge_attr))
        h = F.dropout(h, p=0.1, training=self.training)
        h = self.conv2(h, edge_index, edge_attr=edge_attr) + self.skip(x)
        return self.head(F.elu(h)).squeeze(-1)


def train_gnn(
    episodes: list[tuple[nx.DiGraph, str]],
    epochs: int = 40,
    lr: float = 1e-2,
    checkpoint_path: Path | None = None,
) -> RootCauseGAT:
    """Train RootCauseGAT on labeled (graph, root_cause_service) episodes."""
    model = RootCauseGAT()
    opt = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=1e-4)
    pyg_items = [graph_to_pyg(g, target)[0] for g, target in episodes]
    pyg_items = [d for d in pyg_items if d.y is not None]

    model.train()
    for _ in range(epochs):
        for data in pyg_items:
            opt.zero_grad()
            logits = model(data)
            loss = F.cross_entropy(logits.unsqueeze(0), data.y)
            loss.backward()
            opt.step()

    if checkpoint_path is not None:
        checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
        torch.save(model.state_dict(), checkpoint_path)
    return model


@torch.no_grad()
def rank_gnn(graph: nx.DiGraph, model: RootCauseGAT) -> list[tuple[str, float]]:
    """Score and rank nodes in a NetworkX graph using a trained RootCauseGAT."""
    model.eval()
    data, nodes = graph_to_pyg(graph)
    if not nodes:
        return []
    probs = F.softmax(model(data), dim=0).tolist()
    return sorted(zip(nodes, probs), key=lambda x: x[1], reverse=True)
