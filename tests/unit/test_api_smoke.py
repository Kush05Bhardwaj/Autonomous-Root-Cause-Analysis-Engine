from fastapi.testclient import TestClient

from arcae.api.main import app


def test_api_endpoints_smoke() -> None:
    client = TestClient(app)
    assert client.get("/health").status_code == 200

    graph = client.get("/api/graph")
    assert graph.status_code == 200
    assert len(graph.json()["nodes"]) == 5

    res = client.post("/api/analyze", json={"model": "pagerank", "top_k": 3})
    assert res.status_code == 200
    assert len(res.json()["candidates"]) == 3

    chaos = client.post(
        "/api/chaos/inject",
        json={"service": "payment", "fault_type": "error_rate", "simulate_only": True},
    )
    assert chaos.status_code == 200
    assert chaos.json()["incident"]["candidates"][0]["service"] in {
        "payment",
        "order",
        "api-gateway",
    }
