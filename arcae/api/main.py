"""FastAPI REST + WebSocket inference and Chaos Lab control server."""

from __future__ import annotations

import asyncio
import contextlib
import os
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from arcae.eval.benchmark import FAULT_TYPES, SERVICES, simulate_episode
from arcae.ingest.live_loop import LiveTelemetryPoller
from arcae.rca.ranker import analyze_graph
from arcae.schemas import RCAResult
from testbed.chaos.injector import inject_fault

_DATA_DIR = Path(os.getenv("ARCAE_DATA_DIR", "data"))
_PROM_URL = os.getenv("PROMETHEUS_URL", "http://localhost:9090")
_POLL_INTERVAL_S = float(os.getenv("ARCAE_POLL_INTERVAL_S", "10.0"))

# In-memory state for live dashboard demos; defaults to a simulated sample graph
_current_graph, _ = simulate_episode("inventory", "latency", seed=1)
_incidents: list[RCAResult] = [analyze_graph(_current_graph, model="pagerank", top_k=5)]
_ws_clients: set[WebSocket] = set()
_poller = LiveTelemetryPoller(_DATA_DIR / "otel-spans.jsonl", _PROM_URL)


async def _poll_loop() -> None:
    global _current_graph
    while True:
        live_graph = await asyncio.to_thread(_poller.poll_once)
        if live_graph is not None and live_graph.number_of_nodes() > 0:
            _current_graph = live_graph
            ckpt = _DATA_DIR / "gatv2.pt"
            model = "gnn" if ckpt.exists() else "pagerank"
            _incidents.insert(0, analyze_graph(_current_graph, model=model, top_k=5, checkpoint_path=ckpt))
            await _broadcast_update()
        await asyncio.sleep(_POLL_INTERVAL_S)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    task = asyncio.create_task(_poll_loop())
    try:
        yield
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="ARCAE - Autonomous Root Cause Analysis Engine", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class AnalyzeRequest(BaseModel):
    model: str = "pagerank"  # pagerank | gnn
    top_k: int = 5


class ChaosRequest(BaseModel):
    service: str = "inventory"
    fault_type: str = "latency"
    duration_s: float = 30.0
    simulate_only: bool = True  # Set false when Docker Compose testbed is running


def _serialize_graph() -> dict[str, object]:
    nodes = [
        {
            "id": n,
            "anomaly_score": round(float(d.get("anomaly_score", 0.0)), 3),
            "p95_latency_z": round(float(d.get("p95_latency_z", 0.0)), 2),
            "error_rate_z": round(float(d.get("error_rate_z", 0.0)), 2),
        }
        for n, d in _current_graph.nodes(data=True)
    ]
    edges = [
        {
            "source": u,
            "target": v,
            "call_count": int(d.get("call_count", 0)),
            "edge_error_rate": round(float(d.get("edge_error_rate", 0.0)), 3),
        }
        for u, v, d in _current_graph.edges(data=True)
    ]
    return {"nodes": nodes, "edges": edges, "updated_at": datetime.now(UTC).isoformat()}


async def _broadcast_update() -> None:
    payload = {
        "graph": _serialize_graph(),
        "latest_incident": _incidents[0].model_dump(mode="json") if _incidents else None,
    }
    for ws in list(_ws_clients):
        try:
            await ws.send_json(payload)
        except (WebSocketDisconnect, RuntimeError):
            _ws_clients.discard(ws)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/graph")
async def get_graph() -> dict[str, object]:
    return _serialize_graph()


@app.get("/api/incidents")
async def get_incidents() -> list[RCAResult]:
    return _incidents[:20]


@app.post("/api/analyze", response_model=RCAResult)
async def run_analyze(req: AnalyzeRequest) -> RCAResult:
    ckpt = Path(os.getenv("ARCAE_DATA_DIR", "data")) / "gatv2.pt"
    result = analyze_graph(_current_graph, model=req.model, top_k=req.top_k, checkpoint_path=ckpt)
    _incidents.insert(0, result)
    await _broadcast_update()
    return result


@app.post("/api/chaos/inject")
async def trigger_chaos(req: ChaosRequest) -> dict[str, object]:
    global _current_graph
    if req.service not in SERVICES or req.fault_type not in FAULT_TYPES:
        return {"error": f"Invalid service or fault_type. Services={SERVICES}, Faults={FAULT_TYPES}"}

    if not req.simulate_only:
        inject_fault(req.service, req.fault_type, duration_s=req.duration_s)

    _current_graph, _ = simulate_episode(req.service, req.fault_type, seed=int(datetime.now().timestamp()))
    result = analyze_graph(_current_graph, model="pagerank", top_k=5)
    _incidents.insert(0, result)
    await _broadcast_update()
    return {"injected": req.model_dump(), "incident": result.model_dump(mode="json")}


@app.websocket("/ws/live")
async def ws_live(websocket: WebSocket) -> None:
    await websocket.accept()
    _ws_clients.add(websocket)
    try:
        await websocket.send_json(
            {
                "graph": _serialize_graph(),
                "latest_incident": _incidents[0].model_dump(mode="json") if _incidents else None,
            }
        )
        while True:
            await asyncio.sleep(30)
    except WebSocketDisconnect:
        _ws_clients.discard(websocket)
