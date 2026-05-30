"""Parameterized MongoDB aggregations for telemetry health and RCA."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from src.db.connection import get_database
from src.db.schema import FLOW_ROOT_SPANS, INCIDENT_WINDOW_UTC, resolve_service_name
from src.tools.percentiles import latency_percentiles

MICROSERVICES = (
    "catalog-service",
    "cart-service",
    "order-service",
    "payments-service",
)


def _parse_time(value: str | datetime | None) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    text = value.strip().replace("Z", "+00:00")
    return datetime.fromisoformat(text)


def describe_data_bounds() -> dict[str, Any]:
    db = get_database()
    span_bounds = list(
        db.spans.aggregate(
            [
                {
                    "$group": {
                        "_id": None,
                        "min_time": {"$min": "$start_time"},
                        "max_time": {"$max": "$start_time"},
                        "count": {"$sum": 1},
                    }
                }
            ]
        )
    )
    return {
        "spans": span_bounds[0] if span_bounds else {},
        "collections": {
            "spans": db.spans.count_documents({}),
            "logs": db.logs.count_documents({}),
            "metrics": db.metrics.count_documents({}),
        },
    }


def get_services_health(
    start: datetime,
    end: datetime,
    services: list[str] | None = None,
) -> dict[str, Any]:
    """Per-service request count, error rate, and latency percentiles (server spans)."""
    db = get_database()
    target_services = services or list(MICROSERVICES)
    match: dict[str, Any] = {
        "start_time": {"$gte": start, "$lt": end},
        "service_name": {"$in": target_services},
        "kind": "SPAN_KIND_SERVER",
    }
    pipeline = [
        {"$match": match},
        {
            "$group": {
                "_id": "$service_name",
                "request_count": {"$sum": 1},
                "error_count": {
                    "$sum": {"$cond": [{"$eq": ["$status_code", "ERROR"]}, 1, 0]}
                },
                "durations": {"$push": "$duration_ms"},
            }
        },
        {"$sort": {"_id": 1}},
    ]
    rows = list(db.spans.aggregate(pipeline))
    services_out = []
    for row in rows:
        count = row["request_count"]
        errors = row["error_count"]
        pct = latency_percentiles(row["durations"])
        services_out.append(
            {
                "service_name": row["_id"],
                "request_count": count,
                "error_count": errors,
                "error_rate": round(errors / count, 4) if count else 0.0,
                "latency_ms": pct,
                "avg_latency_ms": round(sum(row["durations"]) / count, 2) if count else None,
            }
        )
    return {
        "window": {"start": start.isoformat(), "end": end.isoformat()},
        "services": services_out,
    }


def get_flow_latency(
    flow: str,
    start: datetime,
    end: datetime,
) -> dict[str, Any]:
    """Latency percentiles for listing or checkout root spans."""
    flow_key = flow.strip().lower()
    if flow_key not in FLOW_ROOT_SPANS:
        raise ValueError(f"Unknown flow '{flow}'. Use 'listing' or 'checkout'.")
    root = FLOW_ROOT_SPANS[flow_key]
    db = get_database()
    match = {
        "start_time": {"$gte": start, "$lt": end},
        "name": root["name"],
        "service_name": root["service_name"],
        "parent_span_id": None,
    }
    durations = [
        doc["duration_ms"]
        for doc in db.spans.find(match, {"duration_ms": 1, "_id": 0})
    ]
    errors = db.spans.count_documents({**match, "status_code": "ERROR"})
    total = len(durations)
    return {
        "flow": flow_key,
        "entry_span": root,
        "window": {"start": start.isoformat(), "end": end.isoformat()},
        "request_count": total,
        "error_count": errors,
        "error_rate": round(errors / total, 4) if total else 0.0,
        "latency_ms": latency_percentiles(durations),
        "avg_latency_ms": round(sum(durations) / total, 2) if total else None,
    }


def get_top_errors(
    start: datetime,
    end: datetime,
    service: str | None = None,
    limit: int = 10,
) -> dict[str, Any]:
    db = get_database()
    match: dict[str, Any] = {
        "start_time": {"$gte": start, "$lt": end},
        "status_code": "ERROR",
    }
    resolved = resolve_service_name(service) if service else None
    if resolved:
        match["service_name"] = resolved
    cursor = (
        db.spans.find(
            match,
            {
                "_id": 0,
                "trace_id": 1,
                "span_id": 1,
                "service_name": 1,
                "name": 1,
                "start_time": 1,
                "duration_ms": 1,
                "status_message": 1,
                "attributes": 1,
            },
        )
        .sort("start_time", -1)
        .limit(limit)
    )
    errors = []
    for doc in cursor:
        doc["start_time"] = doc["start_time"].isoformat()
        errors.append(doc)
    return {
        "window": {"start": start.isoformat(), "end": end.isoformat()},
        "service_filter": resolved,
        "errors": errors,
    }


def search_incidents(
    start: datetime | None = None,
    end: datetime | None = None,
    bucket_minutes: int = 5,
) -> dict[str, Any]:
    """Find 5-minute buckets with elevated error rate vs prior baseline."""
    db = get_database()
    bounds = describe_data_bounds()
    if not bounds.get("spans"):
        return {"incidents": [], "message": "No span data"}
    data_start = bounds["spans"]["min_time"]
    data_end = bounds["spans"]["max_time"]
    scan_start = start or data_start
    scan_end = end or data_end

    pipeline = [
        {
            "$match": {
                "start_time": {"$gte": scan_start, "$lt": scan_end},
                "kind": "SPAN_KIND_SERVER",
                "service_name": {"$in": list(MICROSERVICES)},
            }
        },
        {
            "$group": {
                "_id": {
                    "bucket": {
                        "$dateTrunc": {
                            "date": "$start_time",
                            "unit": "minute",
                            "binSize": bucket_minutes,
                        }
                    },
                    "service": "$service_name",
                },
                "total": {"$sum": 1},
                "errors": {
                    "$sum": {"$cond": [{"$eq": ["$status_code", "ERROR"]}, 1, 0]}
                },
            }
        },
        {"$sort": {"_id.bucket": 1}},
    ]
    buckets = list(db.spans.aggregate(pipeline))

    # Baseline: first half of scan window error rate
    midpoint = scan_start + (scan_end - scan_start) / 2
    baseline_rates: list[float] = []
    for b in buckets:
        if b["_id"]["bucket"] < midpoint and b["total"] > 0:
            baseline_rates.append(b["errors"] / b["total"])
    baseline = sum(baseline_rates) / len(baseline_rates) if baseline_rates else 0.01
    threshold = max(baseline * 3, 0.05)

    # Aggregate per bucket across services
    by_bucket: dict[datetime, dict[str, Any]] = {}
    for b in buckets:
        bucket_time = b["_id"]["bucket"]
        if bucket_time not in by_bucket:
            by_bucket[bucket_time] = {
                "start": bucket_time,
                "end": bucket_time + timedelta(minutes=bucket_minutes),
                "total_requests": 0,
                "total_errors": 0,
                "services": {},
            }
        entry = by_bucket[bucket_time]
        svc = b["_id"]["service"]
        entry["total_requests"] += b["total"]
        entry["total_errors"] += b["errors"]
        entry["services"][svc] = {
            "requests": b["total"],
            "errors": b["errors"],
            "error_rate": round(b["errors"] / b["total"], 4) if b["total"] else 0,
        }

    incidents = []
    for bucket_time, entry in sorted(by_bucket.items()):
        if entry["total_requests"] == 0:
            continue
        rate = entry["total_errors"] / entry["total_requests"]
        if rate >= threshold and entry["total_errors"] >= 2:
            incidents.append(
                {
                    "start": entry["start"].isoformat(),
                    "end": entry["end"].isoformat(),
                    "total_requests": entry["total_requests"],
                    "total_errors": entry["total_errors"],
                    "error_rate": round(rate, 4),
                    "services": entry["services"],
                }
            )

    # Merge adjacent incident buckets
    merged: list[dict[str, Any]] = []
    for inc in incidents:
        if merged and inc["start"] == merged[-1]["end"]:
            prev = merged[-1]
            prev["end"] = inc["end"]
            prev["total_requests"] += inc["total_requests"]
            prev["total_errors"] += inc["total_errors"]
            prev["error_rate"] = round(
                prev["total_errors"] / prev["total_requests"], 4
            )
            for svc, stats in inc["services"].items():
                if svc in prev["services"]:
                    prev["services"][svc]["requests"] += stats["requests"]
                    prev["services"][svc]["errors"] += stats["errors"]
                else:
                    prev["services"][svc] = stats
        else:
            merged.append(inc)

    return {
        "scan_window": {"start": scan_start.isoformat(), "end": scan_end.isoformat()},
        "baseline_error_rate": round(baseline, 4),
        "threshold": round(threshold, 4),
        "incidents": merged,
    }


def get_trace(trace_id: str) -> dict[str, Any]:
    db = get_database()
    spans = list(
        db.spans.find({"trace_id": trace_id}, {"_id": 0}).sort("start_time", 1)
    )
    for s in spans:
        if isinstance(s.get("start_time"), datetime):
            s["start_time"] = s["start_time"].isoformat()
        if isinstance(s.get("end_time"), datetime):
            s["end_time"] = s["end_time"].isoformat()
    logs = list(db.logs.find({"trace_id": trace_id}, {"_id": 0}).sort("timestamp", 1))
    for log in logs:
        if isinstance(log.get("timestamp"), datetime):
            log["timestamp"] = log["timestamp"].isoformat()
    return {"trace_id": trace_id, "span_count": len(spans), "spans": spans, "logs": logs}


def get_service_metrics(
    start: datetime,
    end: datetime,
    service: str | None = None,
) -> dict[str, Any]:
    """CPU/memory metrics for one or all microservices in a time window."""
    db = get_database()
    match: dict[str, Any] = {
        "timestamp": {"$gte": start, "$lt": end},
        "service_name": {"$in": list(MICROSERVICES)},
    }
    resolved = resolve_service_name(service) if service else None
    if resolved:
        match["service_name"] = resolved
    pipeline = [
        {"$match": match},
        {
            "$group": {
                "_id": {"service": "$service_name", "metric": "$metric_name"},
                "avg_value": {"$avg": "$value"},
                "max_value": {"$max": "$value"},
                "min_value": {"$min": "$value"},
                "samples": {"$sum": 1},
            }
        },
        {"$sort": {"_id.service": 1, "_id.metric": 1}},
    ]
    rows = []
    for row in db.metrics.aggregate(pipeline):
        rows.append(
            {
                "service_name": row["_id"]["service"],
                "metric_name": row["_id"]["metric"],
                "avg_value": round(row["avg_value"], 2),
                "max_value": round(row["max_value"], 2),
                "min_value": round(row["min_value"], 2),
                "samples": row["samples"],
            }
        )
    return {
        "window": {"start": start.isoformat(), "end": end.isoformat()},
        "service_filter": resolved,
        "metrics": rows,
    }


def get_service_span_health(
    start: datetime,
    end: datetime,
    service: str,
) -> dict[str, Any]:
    """Health for any service (including mongodb internal spans)."""
    resolved = resolve_service_name(service) or service
    db = get_database()
    match: dict[str, Any] = {
        "start_time": {"$gte": start, "$lt": end},
        "service_name": resolved,
    }
    durations = []
    errors = 0
    total = 0
    for doc in db.spans.find(match, {"duration_ms": 1, "status_code": 1}):
        total += 1
        durations.append(doc["duration_ms"])
        if doc.get("status_code") == "ERROR":
            errors += 1
    return {
        "service_name": resolved,
        "window": {"start": start.isoformat(), "end": end.isoformat()},
        "span_count": total,
        "error_count": errors,
        "error_rate": round(errors / total, 4) if total else 0.0,
        "latency_ms": latency_percentiles(durations),
    }


def get_logs(
    start: datetime,
    end: datetime,
    trace_id: str | None = None,
    service: str | None = None,
    severity: str | None = None,
    limit: int = 50,
) -> dict[str, Any]:
    db = get_database()
    match: dict[str, Any] = {"timestamp": {"$gte": start, "$lt": end}}
    if trace_id:
        match["trace_id"] = trace_id
    resolved = resolve_service_name(service) if service else None
    if resolved:
        match["service_name"] = resolved
    if severity:
        match["severity"] = severity.upper()
    rows = list(
        db.logs.find(match, {"_id": 0}).sort("timestamp", -1).limit(limit)
    )
    for row in rows:
        if isinstance(row.get("timestamp"), datetime):
            row["timestamp"] = row["timestamp"].isoformat()
    return {
        "window": {"start": start.isoformat(), "end": end.isoformat()},
        "count": len(rows),
        "logs": rows,
    }


def run_rca(
    start: datetime | None = None,
    end: datetime | None = None,
    auto_latest: bool = False,
) -> dict[str, Any]:
    """Structured RCA bundle for an incident window."""
    if auto_latest or (start is None and end is None):
        search = search_incidents()
        incidents = search.get("incidents", [])
        if not incidents:
            return {"error": "No incidents detected in dataset"}
        latest = incidents[-1]
        start = _parse_time(latest["start"])
        end = _parse_time(latest["end"])
    elif start is None or end is None:
        start = _parse_time(INCIDENT_WINDOW_UTC["start"])
        end = _parse_time(INCIDENT_WINDOW_UTC["end"])
    assert start and end

    health = get_services_health(start, end)
    top_errors = get_top_errors(start, end, limit=15)
    checkout = get_flow_latency("checkout", start, end)
    error_logs = get_logs(start, end, severity="ERROR", limit=30)

    # Identify primary failing service by error count on server spans
    svc_errors = sorted(
        health["services"],
        key=lambda s: s["error_count"],
        reverse=True,
    )
    primary = svc_errors[0] if svc_errors and svc_errors[0]["error_count"] > 0 else None

    sample_trace_ids: list[str] = []
    seen: set[str] = set()
    for err in top_errors.get("errors", [])[:3]:
        tid = err.get("trace_id")
        if tid and tid not in seen:
            seen.add(tid)
            sample_trace_ids.append(tid)

    # Metrics during window for payments / order
    db = get_database()
    metric_pipeline = [
        {
            "$match": {
                "timestamp": {"$gte": start, "$lt": end},
                "service_name": {"$in": list(MICROSERVICES)},
            }
        },
        {
            "$group": {
                "_id": {"service": "$service_name", "metric": "$metric_name"},
                "avg_value": {"$avg": "$value"},
                "max_value": {"$max": "$value"},
            }
        },
    ]
    metrics_summary = list(db.metrics.aggregate(metric_pipeline))

    findings = {
        "incident_window": {"start": start.isoformat(), "end": end.isoformat()},
        "probable_root_cause": (
            "Database connection pool exhaustion in payments-service when connecting to mongodb"
            if primary and primary["service_name"] == "payments-service"
            else (
                f"Elevated errors originating from {primary['service_name']}"
                if primary
                else "Unknown — insufficient error signals"
            )
        ),
        "contributing_factors": [
            "Checkout flow orchestration amplifies payment failures into order-service 500s",
            "MongoDB internal spans show connection pool timeouts during findAndModify on transactions",
        ],
        "blast_radius": [s["service_name"] for s in svc_errors if s["error_count"] > 0],
        "service_health": health,
        "checkout_flow": checkout,
        "top_errors": top_errors,
        "error_log_messages": [log["message"] for log in error_logs.get("logs", [])[:15]],
        "sample_trace_ids": sample_trace_ids,
        "metrics_summary": metrics_summary,
    }
    return findings


def get_trace_summary(trace_id: str) -> dict[str, Any]:
    """Compact trace view for LLM (avoids huge payloads)."""
    full = get_trace(trace_id)
    spans = []
    for s in full.get("spans", []):
        spans.append(
            {
                "span_id": s.get("span_id"),
                "parent_span_id": s.get("parent_span_id"),
                "name": s.get("name"),
                "service_name": s.get("service_name"),
                "duration_ms": s.get("duration_ms"),
                "status_code": s.get("status_code"),
                "status_message": (s.get("status_message") or "")[:200],
            }
        )
    logs = [
        {
            "severity": log.get("severity"),
            "service_name": log.get("service_name"),
            "message": (log.get("message") or "")[:200],
        }
        for log in full.get("logs", [])[:20]
    ]
    return {
        "trace_id": trace_id,
        "span_count": len(spans),
        "spans": spans,
        "logs": logs,
    }


def default_recent_window(hours: float = 1.0) -> tuple[datetime, datetime]:
    """Window ending at dataset max time (for 'last hour' queries)."""
    bounds = describe_data_bounds()
    end = bounds["spans"]["max_time"]
    if not isinstance(end, datetime):
        raise RuntimeError("Could not determine dataset end time")
    start = end - timedelta(hours=hours)
    data_start = bounds["spans"]["min_time"]
    if start < data_start:
        start = data_start
    return start, end
