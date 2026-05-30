#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DATA="${ROOT}/data"
DB="${MONGO_DB:-telemetry}"

for f in spans.json logs.json metrics.json; do
  if [[ ! -f "${DATA}/${f}" ]]; then
    echo "Missing ${DATA}/${f}. Copy dataset files into data/ first." >&2
    exit 1
  fi
done

mongoimport --db "${DB}" --collection spans   --drop --file "${DATA}/spans.json"
mongoimport --db "${DB}" --collection logs    --drop --file "${DATA}/logs.json"
mongoimport --db "${DB}" --collection metrics --drop --file "${DATA}/metrics.json"

echo "Imported telemetry DB: spans, logs, metrics"
