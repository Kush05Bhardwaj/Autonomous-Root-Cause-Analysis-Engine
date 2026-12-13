"""Controlled fault injector and ground-truth manifest writer."""

from __future__ import annotations

import argparse
import os
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import duckdb
import httpx

SERVICE_PORTS = {
    "api-gateway": 8001,
    "auth": 8002,
    "order": 8003,
    "inventory": 8004,
    "payment": 8005,
}


def record_manifest(
    db_path: Path,
    episode_id: str,
    root_cause_service: str,
    fault_type: str,
    start_ts: datetime,
    end_ts: datetime,
) -> None:
    """Persist ground-truth fault episode metadata to DuckDB."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path))
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS fault_manifests (
            episode_id VARCHAR PRIMARY KEY,
            root_cause_service VARCHAR,
            fault_type VARCHAR,
            start_ts TIMESTAMP,
            end_ts TIMESTAMP
        )
        """
    )
    con.execute(
        "INSERT OR REPLACE INTO fault_manifests VALUES (?, ?, ?, ?, ?)",
        [episode_id, root_cause_service, fault_type, start_ts.replace(tzinfo=None), end_ts.replace(tzinfo=None)],
    )
    con.close()


def inject_fault(
    service: str,
    fault_type: str,
    duration_s: float = 30.0,
    delay_ms: float = 1200.0,
    error_rate: float = 0.6,
    cpu_workers: int = 2,
    base_url: str | None = None,
    db_path: Path | None = None,
) -> dict[str, object]:
    """Trigger a fault on a target testbed service and log ground truth."""
    if service not in SERVICE_PORTS and base_url is None:
        raise ValueError(f"Unknown service {service!r}; choose from {list(SERVICE_PORTS)}")
    default_url = (
        f"http://{service}:8000" if os.getenv("IN_DOCKER") == "1" else f"http://localhost:{SERVICE_PORTS[service]}"
    )
    url = base_url or default_url
    episode_id = str(uuid.uuid4())[:8]
    start_ts = datetime.now(UTC)
    end_ts = start_ts + timedelta(seconds=duration_s)

    payload = {
        "fault_type": fault_type,
        "delay_ms": delay_ms,
        "error_rate": error_rate,
        "cpu_workers": cpu_workers,
        "duration_s": duration_s,
    }
    resp = httpx.post(f"{url}/chaos", json=payload, timeout=5.0)
    resp.raise_for_status()

    target_db = db_path or Path(os.getenv("ARCAE_DATA_DIR", "data")) / "arcae.duckdb"
    record_manifest(target_db, episode_id, service, fault_type, start_ts, end_ts)
    return {
        "episode_id": episode_id,
        "root_cause_service": service,
        "fault_type": fault_type,
        "start_ts": start_ts.isoformat(),
        "end_ts": end_ts.isoformat(),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Inject a controlled fault into ARCAE testbed")
    parser.add_argument("--service", required=True, choices=list(SERVICE_PORTS))
    parser.add_argument(
        "--fault",
        required=True,
        choices=["latency", "error_rate", "cpu_stress", "dependency_timeout"],
    )
    parser.add_argument("--duration", type=float, default=30.0)
    args = parser.parse_args()
    print(inject_fault(args.service, args.fault, duration_s=args.duration))
