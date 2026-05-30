#!/usr/bin/env bash
# Run the agent from the project root (fixes "No module named 'src'").
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONPATH="${PWD}"
if [[ -f .venv/bin/activate ]]; then
  source .venv/bin/activate
fi
exec python -m src.cli "$@"
