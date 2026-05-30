"""Smoke tests against imported telemetry data."""

import os
import sys
from datetime import datetime, timezone

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.tools.queries import (
    default_recent_window,
    describe_data_bounds,
    get_flow_latency,
    get_services_health,
    get_top_errors,
    get_trace,
    run_rca,
    search_incidents,
)

pytestmark = pytest.mark.skipif(
    os.environ.get("SKIP_MONGO_TESTS") == "1",
    reason="MongoDB tests disabled",
)


def test_data_imported():
    bounds = describe_data_bounds()
    assert bounds["collections"]["spans"] == 1100
    assert bounds["collections"]["logs"] == 717


def test_services_health_last_hour():
    start, end = default_recent_window(1.0)
    result = get_services_health(start, end)
    assert len(result["services"]) >= 4
    names = {s["service_name"] for s in result["services"]}
    assert "order-service" in names


def test_checkout_flow_latency():
    start = datetime(2026, 5, 26, 9, 0, tzinfo=timezone.utc)
    end = datetime(2026, 5, 26, 13, 0, tzinfo=timezone.utc)
    baseline = get_flow_latency("checkout", start, end)
    assert baseline["error_rate"] == 0.0
    assert baseline["latency_ms"]["p99"] is not None
    assert baseline["latency_ms"]["p99"] < 500


def test_incident_window_errors():
    start = datetime(2026, 5, 26, 14, 0, tzinfo=timezone.utc)
    end = datetime(2026, 5, 26, 14, 45, tzinfo=timezone.utc)
    incident = get_flow_latency("checkout", start, end)
    assert incident["error_rate"] > 0.5
    assert incident["latency_ms"]["p99"] and incident["latency_ms"]["p99"] > 1000


def test_search_incidents_finds_planted():
    result = search_incidents()
    assert len(result["incidents"]) >= 1
    latest = result["incidents"][-1]
    assert latest["total_errors"] >= 2


def test_rca_auto_latest():
    rca = run_rca(auto_latest=True)
    assert "payments-service" in rca["blast_radius"] or "order-service" in rca["blast_radius"]
    assert "connection pool" in rca["probable_root_cause"].lower() or "pool" in str(
        rca.get("top_errors", {})
    ).lower()


def test_get_trace_and_errors():
    errors = get_top_errors(
        datetime(2026, 5, 26, 14, 0, tzinfo=timezone.utc),
        datetime(2026, 5, 26, 14, 10, tzinfo=timezone.utc),
        service="payments-service",
        limit=1,
    )
    assert errors["errors"]
    trace = get_trace(errors["errors"][0]["trace_id"])
    assert trace["span_count"] >= 2
