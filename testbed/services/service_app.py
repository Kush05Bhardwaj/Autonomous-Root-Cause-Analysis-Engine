"""Parameterized FastAPI microservice used for all 5 testbed nodes."""

from __future__ import annotations

import asyncio
import os
import random
import time

import httpx
from fastapi import FastAPI, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel

from testbed.common.telemetry import setup_telemetry

SERVICE_NAME = os.getenv("SERVICE_NAME", "api-gateway")
DOWNSTREAM_URLS = [u.strip() for u in os.getenv("DOWNSTREAM_URLS", "").split(",") if u.strip()]

app = FastAPI(title=f"ARCAE Testbed - {SERVICE_NAME}")
logger = setup_telemetry(app, SERVICE_NAME)

REQ_COUNT = Counter("http_requests_total", "Total HTTP requests", ["service", "status"])
REQ_LATENCY = Histogram("http_request_duration_seconds", "Request latency", ["service"])

# In-memory fault state controlled by Chaos Injector
_chaos: dict[str, float | int | str] = {
    "fault_type": "none",
    "delay_ms": 0.0,
    "error_rate": 0.0,
    "cpu_workers": 0,
    "expires_at": 0.0,
}


class ChaosConfig(BaseModel):
    fault_type: str = "none"  # none | latency | error_rate | cpu_stress | dependency_timeout
    delay_ms: float = 0.0
    error_rate: float = 0.0
    cpu_workers: int = 0
    duration_s: float = 30.0


def _active_chaos() -> dict[str, float | int | str]:
    if time.time() > float(_chaos["expires_at"]):
        _chaos.update({"fault_type": "none", "delay_ms": 0.0, "error_rate": 0.0, "cpu_workers": 0})
    return _chaos


def _burn_cpu(ms: float = 50.0) -> None:
    end = time.perf_counter() + ms / 1000.0
    x = 1.0
    while time.perf_counter() < end:
        x = (x * 1.00001) % 999983.0


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": SERVICE_NAME}


@app.get("/metrics")
async def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/chaos")
async def set_chaos(cfg: ChaosConfig) -> dict[str, object]:
    _chaos.update(
        {
            "fault_type": cfg.fault_type,
            "delay_ms": cfg.delay_ms,
            "error_rate": cfg.error_rate,
            "cpu_workers": cfg.cpu_workers,
            "expires_at": time.time() + cfg.duration_s,
        }
    )
    logger.warning(f"Chaos injected on {SERVICE_NAME}: {cfg.fault_type}")
    return {"service": SERVICE_NAME, "active": _chaos}


@app.api_route("/{path:path}", methods=["GET", "POST"])
async def handle_request(path: str) -> dict[str, object]:
    start = time.perf_counter()
    chaos = _active_chaos()
    fault = str(chaos["fault_type"])

    try:
        if fault in ("latency", "dependency_timeout"):
            await asyncio.sleep(float(chaos["delay_ms"]) / 1000.0)
        elif fault == "cpu_stress":
            _burn_cpu(80.0 * max(1, int(chaos["cpu_workers"])))
        elif fault == "error_rate" and random.random() < float(chaos["error_rate"]):
            logger.error(f"Injected 500 failure in {SERVICE_NAME} on /{path}")
            raise HTTPException(status_code=500, detail=f"Injected error in {SERVICE_NAME}")

        downstream_results = []
        if DOWNSTREAM_URLS:
            async with httpx.AsyncClient(timeout=2.0) as client:
                for url in DOWNSTREAM_URLS:
                    resp = await client.get(url)
                    if resp.status_code >= 500:
                        logger.error(f"Downstream call failed: {url} status={resp.status_code}")
                        raise HTTPException(status_code=502, detail=f"Downstream failure: {url}")
                    downstream_results.append(resp.json())

        REQ_COUNT.labels(service=SERVICE_NAME, status="200").inc()
        logger.info(f"Handled /{path} in {SERVICE_NAME}")
        return {"service": SERVICE_NAME, "path": path, "downstream": downstream_results}
    except HTTPException:
        REQ_COUNT.labels(service=SERVICE_NAME, status="500").inc()
        raise
    except httpx.HTTPError as exc:
        REQ_COUNT.labels(service=SERVICE_NAME, status="504").inc()
        logger.error(f"Downstream timeout in {SERVICE_NAME}: {exc}")
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    finally:
        REQ_LATENCY.labels(service=SERVICE_NAME).observe(time.perf_counter() - start)
