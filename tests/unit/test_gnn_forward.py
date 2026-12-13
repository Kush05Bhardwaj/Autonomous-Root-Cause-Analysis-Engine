import networkx as nx

from arcae.rca.dataset import graph_to_pyg
from arcae.rca.gnn_model import RootCauseGAT, rank_gnn


def test_gnn_forward_and_ranking_shape() -> None:
    g = nx.DiGraph()
    g.add_node("api-gateway", anomaly_score=2.0, p95_latency_z=2.1, onset_ts=110.0)
    g.add_node("order", anomaly_score=3.5, p95_latency_z=3.0, onset_ts=105.0)
    g.add_node("payment", anomaly_score=7.0, p95_latency_z=8.0, onset_ts=90.0)
    g.add_edge("api-gateway", "order", call_count=10, edge_error_rate=0.3, avg_duration_ms=100.0)
    g.add_edge("order", "payment", call_count=10, edge_error_rate=0.7, avg_duration_ms=300.0)

    data, nodes = graph_to_pyg(g, target_service="payment")
    assert data.x.shape == (3, 9)
    assert data.y.item() == nodes.index("payment")

    model = RootCauseGAT()
    logits = model(data)
    assert logits.shape == (3,)

    ranked = rank_gnn(g, model)
    assert len(ranked) == 3
