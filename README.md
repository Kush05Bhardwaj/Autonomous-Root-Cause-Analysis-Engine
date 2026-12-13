# ARCAE — Autonomous Root Cause Analysis Engine

OpenTelemetry-native Root Cause Analysis (RCA) engine that builds live service dependency graphs from distributed traces, detects metric/log anomalies (`MAD Z-Score`, `IsolationForest`, `Drain3`), and localizes root causes using both a **Personalized PageRank** baseline and a **PyTorch Geometric `GATv2` Graph Neural Network**.

## Architecture

```mermaid
flowchart LR
    Testbed["5-Service OTel Testbed + Chaos Injector"] -->|"OTLP + Metrics + Logs"| Store["OTel Collector / Prometheus / DuckDB"]
    Store --> Signals["Drain3 Log Parser + MAD/IForest Anomaly Detector"]
    Signals --> Graph["NetworkX Dependency Graph"]
    Graph --> Models["Personalized PageRank & GATv2 GNN"]
    Models --> API["FastAPI (REST + WS)"] --> UI["Next.js + React Flow UI"]
```

## Quickstart

### 1. Run Python Engine & Benchmark Locally
```bash
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev,ml]"
pytest
python -m arcae.eval.benchmark --episodes 30
```

### 2. Run API + Dashboard
```bash
uvicorn arcae.api.main:app --reload --port 8080
cd frontend && npm install && npm run dev
```

### 3. Full Docker Compose Testbed
```bash
docker compose up -d --build
python -m testbed.chaos.injector --service inventory --fault latency --duration 30
```
