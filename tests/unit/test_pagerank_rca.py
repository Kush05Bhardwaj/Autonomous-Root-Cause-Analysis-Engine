import networkx as nx

from arcae.rca.pagerank import rank_pagerank


def test_pagerank_ranks_upstream_root_cause_first() -> None:
    g = nx.DiGraph()
    g.add_node("api-gateway", anomaly_score=3.0, onset_ts=110.0)
    g.add_node("order", anomaly_score=4.0, onset_ts=105.0)
    g.add_node("inventory", anomaly_score=6.5, onset_ts=90.0)
    g.add_edge("api-gateway", "order", edge_error_rate=0.4)
    g.add_edge("order", "inventory", edge_error_rate=0.8)

    ranked = rank_pagerank(g)
    assert ranked[0][0] == "inventory"
    assert sum(s for _, s in ranked) > 0.99
