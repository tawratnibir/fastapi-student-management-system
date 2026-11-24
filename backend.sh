#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [ -x ".venv/bin/python" ]; then
  PYTHON_BIN=".venv/bin/python"
else
  PYTHON_BIN="python3"
fi

echo "Starting FastAPI backend at http://127.0.0.1:8005"
echo "Swagger UI: http://127.0.0.1:8005/docs"
exec "$PYTHON_BIN" main.py
