# Telemetry Intelligence Agent

A conversational **terminal CLI** that performs **system health checks** and **root-cause analysis (RCA)** over OpenTelemetry-style telemetry (traces, logs, metrics) for a synthetic e-commerce microservice stack. Data lives in **MongoDB**; reasoning uses any **OpenAI-compatible** LLM via environment variables (no secrets in the Docker image).

## System under test

| Service | Role |
|---------|------|
| `catalog-service` | Product listings + cart personalization |
| `cart-service` | Shopping cart |
| `order-service` | Checkout orchestration |
| `payments-service` | Payments |
| `mongodb` | DB spans (internal) |

**Flows:** Listing (`GET /products` → `GET /cart/signals`) · Checkout (`POST /checkout` → cart + payments → mongodb)

**Planted incident (dataset):** `2026-05-26T14:00:00Z` – `2026-05-26T14:45:00Z` — connection pool exhaustion in `payments-service` → `mongodb`, cascading checkout failures.

## Architecture

```text
Terminal (CLI)
    → LLM agent (OpenAI SDK, tool-calling)
        → Tool layer (parameterized MongoDB aggregations)
            → MongoDB database `telemetry`
                collections: spans | logs | metrics
```

### Agent tools

| Tool | Purpose |
|------|---------|
| `describe_data_bounds` | Dataset time range and document counts |
| `get_services_health` | Per-service error rate, latency percentiles |
| `get_flow_latency` | Checkout or listing end-to-end latency |
| `get_service_metrics` | CPU / memory metrics |
| `get_service_span_health` | Health for `mongodb` or any service |
| `get_top_errors` | Sample error spans + trace IDs |
| `search_incidents` | Detect elevated error-rate windows |
| `get_trace` | Compact span tree + logs for a trace |
| `get_logs` | Logs by time / severity / service |
| `run_rca` | Structured RCA bundle |

Design choices: **no raw LLM-generated Mongo queries** — all metrics go through tested aggregations. Tool outputs are **truncated** to stay within LLM context limits. See [docs/schema.md](docs/schema.md).

## Prerequisites

- **MongoDB 7+** with the assessment dataset imported
- **Docker** (for reviewer-style run) or **Python 3.12+** (local dev)
- **LLM API key** — OpenAI, Groq, Gemini, Ollama, etc. (OpenAI-compatible HTTP API)

Dataset files (`spans.json`, `logs.json`, `metrics.json`) are included under [`data/`](data/). Import instructions are in [`data/README.md`](data/README.md).

## 1. Import telemetry into MongoDB

```bash
./scripts/import_dataset.sh
```

Equivalent:

```bash
mongoimport --db telemetry --collection spans   --drop --file data/spans.json
mongoimport --db telemetry --collection logs    --drop --file data/logs.json
mongoimport --db telemetry --collection metrics --drop --file data/metrics.json
```

Verify: `1100` spans, `717` logs, `872` metrics (approx.).

## 2. Run locally (development)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# Edit .env with your API key and provider settings

export PYTHONPATH=.
./run.sh
# or: python -m src.cli
```

### Environment variables

| Variable | Required | Description |
|----------|----------|-------------|
| `MONGO_URI` | Yes | e.g. `mongodb://localhost:27017/telemetry` |
| `LLM_API_KEY` | Yes (for chat) | API key for your LLM provider |
| `LLM_BASE_URL` | No | OpenAI-compatible base URL (Groq, Gemini, Ollama, …) |
| `LLM_MODEL` | No | Model id (default `gpt-4o-mini` if omitted) |

**OpenAI (reviewer default — only `LLM_API_KEY` required):**

```bash
export LLM_API_KEY=sk-...
export LLM_MODEL=gpt-4o-mini
```

**Groq (free tier example):**

```bash
export LLM_API_KEY=gsk_...
export LLM_BASE_URL=https://api.groq.com/openai/v1
export LLM_MODEL=llama-3.3-70b-versatile
```

**Google Gemini:**

```bash
export LLM_API_KEY=...
export LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
export LLM_MODEL=gemini-2.0-flash
```

CLI commands: `/help`, `/reset`, `/bounds`, `exit`

### Test without LLM

```bash
python scripts/dry_run_reviewer_queries.py
pytest tests/ -v
```

## 3. Docker (assessment command)

Build:

```bash
docker build -t telemetry-agent:latest .
```

Run (MongoDB on **host**, data already imported):

```bash
docker run -it \
  --env MONGO_URI=mongodb://host.docker.internal:27017/telemetry \
  --env LLM_API_KEY=<your-key> \
  telemetry-agent:latest
```

**Non-OpenAI providers** — pass additional env vars:

```bash
docker run -it \
  --env MONGO_URI=mongodb://host.docker.internal:27017/telemetry \
  --env LLM_API_KEY=<your-key> \
  --env LLM_BASE_URL=https://api.groq.com/openai/v1 \
  --env LLM_MODEL=llama-3.3-70b-versatile \
  telemetry-agent:latest
```

**Linux** (if `host.docker.internal` fails):

```bash
docker run -it \
  --add-host=host.docker.internal:host-gateway \
  --env MONGO_URI=mongodb://host.docker.internal:27017/telemetry \
  --env LLM_API_KEY=<your-key> \
  telemetry-agent:latest
```

### Export image for Google Drive submission

```bash
docker save telemetry-agent:latest -o telemetry-agent.tar
```

Upload `telemetry-agent.tar` to the shared Google Drive folder from the assessment email.

## Sample reviewer queries

```text
> What is the overall health of the system right now?
> Which service has the highest error rate in the last hour?
> Is the checkout flow operating within normal latency bounds?
> Run RCA on the most recent incident you can find in the data
```

**Note:** “Right now” / “last hour” refer to the **last hour of the dataset** (often healthy post-incident). For the planted incident, ask explicitly for `2026-05-26T14:00:00Z` to `2026-05-26T14:45:00Z` or use `run_rca` with `auto_latest`.

## Submission checklist

1. **GitHub** — this repository (public or access for reviewers)
2. **Docker image** — `telemetry-agent.tar` on Google Drive
3. **Screen recording** — import, `docker run`, sample queries + RCA
4. **Transcripts** — Cursor/agent sessions in [`transcripts/`](transcripts/)

## Project layout

```text
src/
  cli.py           # Interactive REPL
  agent/           # LLM + tool orchestration
  tools/queries.py # Mongo aggregations
  db/              # Connection + service aliases
  rca/             # RCA exports
scripts/           # import_dataset.sh, dry_run_reviewer_queries.py
data/              # JSON telemetry dump
docs/schema.md
tests/
Dockerfile
run.sh
```

## License

Intern assessment submission.
