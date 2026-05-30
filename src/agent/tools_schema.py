"""OpenAI function-calling tool definitions."""

TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "describe_data_bounds",
            "description": "Get dataset time range and collection document counts.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_services_health",
            "description": "Per-service health for the four HTTP microservices (server spans only). Not for mongodb.",
            "parameters": {
                "type": "object",
                "properties": {
                    "start_iso": {"type": "string", "description": "ISO8601 UTC start"},
                    "end_iso": {"type": "string", "description": "ISO8601 UTC end"},
                    "hours_back": {
                        "type": "number",
                        "description": "Alternative: last N hours ending at dataset max time",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_service_metrics",
            "description": "CPU and memory metrics (process.cpu.utilization, process.memory.usage) for services in a time window.",
            "parameters": {
                "type": "object",
                "properties": {
                    "start_iso": {"type": "string", "description": "e.g. 2026-05-26T14:00:00Z"},
                    "end_iso": {"type": "string", "description": "e.g. 2026-05-26T14:45:00Z"},
                    "service": {"type": "string", "description": "e.g. payments-service"},
                },
                "required": ["start_iso", "end_iso"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_service_span_health",
            "description": "Span errors and latency for any service including mongodb (all span kinds).",
            "parameters": {
                "type": "object",
                "properties": {
                    "service": {"type": "string"},
                    "start_iso": {"type": "string"},
                    "end_iso": {"type": "string"},
                    "hours_back": {"type": "number"},
                },
                "required": ["service"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_flow_latency",
            "description": "Checkout or listing flow end-to-end latency percentiles and error rate.",
            "parameters": {
                "type": "object",
                "properties": {
                    "flow": {"type": "string", "enum": ["checkout", "listing"]},
                    "start_iso": {"type": "string"},
                    "end_iso": {"type": "string"},
                    "hours_back": {"type": "number"},
                    "compare_baseline_hours": {
                        "type": "number",
                        "description": "If set, also return baseline from earlier window of same length",
                    },
                },
                "required": ["flow"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_top_errors",
            "description": "Sample error spans with trace IDs and messages.",
            "parameters": {
                "type": "object",
                "properties": {
                    "start_iso": {"type": "string"},
                    "end_iso": {"type": "string"},
                    "service": {"type": "string"},
                    "limit": {"type": "integer"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_incidents",
            "description": "Detect anomaly windows with elevated error rates.",
            "parameters": {
                "type": "object",
                "properties": {
                    "start_iso": {"type": "string"},
                    "end_iso": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_trace",
            "description": "Compact span tree and logs for a trace_id (use after RCA gives sample_trace_ids).",
            "parameters": {
                "type": "object",
                "properties": {
                    "trace_id": {"type": "string"},
                },
                "required": ["trace_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_logs",
            "description": "Query logs by time window, optional trace_id, service, severity.",
            "parameters": {
                "type": "object",
                "properties": {
                    "start_iso": {"type": "string"},
                    "end_iso": {"type": "string"},
                    "trace_id": {"type": "string"},
                    "service": {"type": "string"},
                    "severity": {"type": "string"},
                    "limit": {"type": "integer"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_rca",
            "description": "Run root-cause analysis for an incident window or auto-detect latest incident.",
            "parameters": {
                "type": "object",
                "properties": {
                    "start_iso": {"type": "string"},
                    "end_iso": {"type": "string"},
                    "auto_latest": {"type": "boolean"},
                },
            },
        },
    },
]
