"""Service name resolution and flow definitions."""

SERVICE_ALIASES: dict[str, str] = {
    "catalog": "catalog-service",
    "catalog service": "catalog-service",
    "catalog-service": "catalog-service",
    "cart": "cart-service",
    "shopping cart": "cart-service",
    "cart-service": "cart-service",
    "order": "order-service",
    "order service": "order-service",
    "order-service": "order-service",
    "checkout": "order-service",
    "payments": "payments-service",
    "payment": "payments-service",
    "payments service": "payments-service",
    "payments-service": "payments-service",
    "mongodb": "mongodb",
    "mongo": "mongodb",
    "database": "mongodb",
}

FLOW_ROOT_SPANS = {
    "listing": {"name": "GET /products", "service_name": "catalog-service"},
    "checkout": {"name": "POST /checkout", "service_name": "order-service"},
}

INCIDENT_WINDOW_UTC = {
    "start": "2026-05-26T14:00:00Z",
    "end": "2026-05-26T14:45:00Z",
}


def resolve_service_name(name: str | None) -> str | None:
    if not name:
        return None
    key = name.strip().lower()
    return SERVICE_ALIASES.get(key, name if name.endswith("-service") or name == "mongodb" else None)
