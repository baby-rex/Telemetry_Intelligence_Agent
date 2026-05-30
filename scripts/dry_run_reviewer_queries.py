#!/usr/bin/env python3
"""Run reviewer sample queries using tools only (no LLM)."""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from datetime import datetime, timezone

from src.tools.queries import (
    default_recent_window,
    get_flow_latency,
    get_services_health,
    run_rca,
)


def main() -> None:
    start, end = default_recent_window(1.0)

    print("=== 1. Overall health (last hour) ===")
    print(json.dumps(get_services_health(start, end), indent=2, default=str))

    health = get_services_health(start, end)
    top = max(health["services"], key=lambda s: s["error_rate"])
    print("\n=== 2. Highest error rate (last hour) ===")
    print(f"{top['service_name']}: {top['error_rate']*100:.2f}% ({top['error_count']}/{top['request_count']})")

    print("\n=== 3. Checkout latency vs baseline ===")
    checkout = get_flow_latency("checkout", start, end)
    # manual baseline compare
    duration = end - start
    baseline_start = start - duration
    from src.tools.queries import describe_data_bounds

    bounds = describe_data_bounds()
    if baseline_start < bounds["spans"]["min_time"]:
        baseline_start = bounds["spans"]["min_time"]
    baseline = get_flow_latency("checkout", baseline_start, start)
    within = (
        checkout["latency_ms"]["p99"] is not None
        and baseline["latency_ms"]["p99"] is not None
        and checkout["latency_ms"]["p99"] <= baseline["latency_ms"]["p99"] * 2
    )
    print(json.dumps({"current": checkout, "baseline": baseline, "within_bounds": within}, indent=2, default=str))

    print("\n=== 4. RCA latest incident ===")
    print(json.dumps(run_rca(auto_latest=True), indent=2, default=str)[:4000])

    print("\n=== 5. Time-bounded RCA 14:00-14:45 ===")
    inc_start = datetime(2026, 5, 26, 14, 0, tzinfo=timezone.utc)
    inc_end = datetime(2026, 5, 26, 14, 45, tzinfo=timezone.utc)
    print(json.dumps(run_rca(start=inc_start, end=inc_end), indent=2, default=str)[:4000])


if __name__ == "__main__":
    main()
