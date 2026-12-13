from datetime import UTC, datetime

from arcae.logs.drain_parser import DrainLogParser
from arcae.schemas import LogRecord


def test_drain_parser_extracts_templates_and_spikes() -> None:
    parser = DrainLogParser()
    now = datetime.now(UTC)
    baseline = [
        LogRecord(service="order", timestamp=now, level="INFO", message="Processed order 101"),
        LogRecord(service="order", timestamp=now, level="INFO", message="Processed order 102"),
    ]
    window = [
        LogRecord(
            service="inventory",
            timestamp=now,
            level="ERROR",
            message="DB timeout after 1200ms on item 44",
        ),
        LogRecord(
            service="inventory",
            timestamp=now,
            level="ERROR",
            message="DB timeout after 1350ms on item 99",
        ),
        LogRecord(
            service="inventory",
            timestamp=now,
            level="ERROR",
            message="DB timeout after 1410ms on item 12",
        ),
    ]
    spikes, templates = parser.compute_error_spikes(baseline, window)
    assert spikes["inventory"] > 1.0
    assert len(templates["inventory"]) >= 1
    assert "DB timeout" in templates["inventory"][0]
