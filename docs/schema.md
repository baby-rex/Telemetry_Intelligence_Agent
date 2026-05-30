# Telemetry dataset schema

Source: dataset `README.md` (Oel-Data-Set). Database: **`telemetry`**.

## Collections

| Collection | Documents | Purpose |
|------------|-----------|---------|
| `spans` | 1100 | Distributed traces |
| `logs` | 717 | Structured logs linked to traces |
| `metrics` | 872 | CPU/memory samples per service |

## Time range

- **Date**: `2026-05-26` (UTC)
- **Baseline**: roughly `09:00`–`13:59` UTC
- **Planted incident**: `14:00`–`14:45` UTC — connection pool exhaustion in `payments-service` → `mongodb`, cascading checkout failures

## Services (`service_name`)

| Value | Role |
|-------|------|
| `catalog-service` | Product listings |
| `cart-service` | Cart / signals |
| `order-service` | Checkout orchestration |
| `payments-service` | Payment processing |
| `mongodb` | DB spans (internal) |

## Spans (`spans`)

| Field | Type | Notes |
|-------|------|-------|
| `trace_id` | string | Hex trace ID |
| `span_id` | string | Hex span ID |
| `parent_span_id` | string \| null | Parent span |
| `name` | string | e.g. `POST /checkout`, `GET /products` |
| `service_name` | string | Service identifier |
| `kind` | string | `SPAN_KIND_SERVER`, `SPAN_KIND_INTERNAL` |
| `start_time` | Date | MongoDB date from Extended JSON |
| `end_time` | Date | End timestamp |
| `duration_ms` | number | Latency in milliseconds |
| `status_code` | string | `OK` or `ERROR` |
| `status_message` | string | Error detail when ERROR |
| `attributes` | object | `http.*`, `db.*`, `error.type` |

**Flow entry spans**

- Listing: `name` = `GET /products`, `service_name` = `catalog-service`, `parent_span_id` = null
- Checkout: `name` = `POST /checkout`, `service_name` = `order-service`, `parent_span_id` = null

## Logs (`logs`)

| Field | Type |
|-------|------|
| `timestamp` | Date |
| `trace_id` | string |
| `span_id` | string |
| `service_name` | string |
| `severity` | string | `INFO`, `WARN`, `ERROR` |
| `message` | string |

## Metrics (`metrics`)

| Field | Type |
|-------|------|
| `timestamp` | Date |
| `metric_name` | string | `process.cpu.utilization`, `process.memory.usage` |
| `service_name` | string |
| `value` | number |
| `unit` | string |

## Import

```bash
./scripts/import_dataset.sh
```

Or from `data/`:

```bash
mongoimport --db telemetry --collection spans   --drop --file data/spans.json
mongoimport --db telemetry --collection logs    --drop --file data/logs.json
mongoimport --db telemetry --collection metrics --drop --file data/metrics.json
```
