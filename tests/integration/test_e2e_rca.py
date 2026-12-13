from arcae.eval.benchmark import run_benchmark, simulate_episode
from arcae.rca.ranker import analyze_graph


def test_e2e_rca_pipeline_and_benchmark() -> None:
    graph, truth = simulate_episode("inventory", "latency", seed=7)
    result = analyze_graph(graph, model="pagerank", top_k=3)
    top_services = [c.service for c in result.candidates]
    assert truth in top_services
    assert result.candidates[0].evidence

    bench = run_benchmark(episodes=15, seed=42)
    assert bench["pagerank"]["AC@3"] >= 0.80
    assert bench["gatv2"]["AC@3"] >= 0.80
