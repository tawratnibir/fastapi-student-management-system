#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [ -x ".venv/bin/python" ]; then
  PYTHON_BIN=".venv/bin/python"
else
  PYTHON_BIN="python3"
fi

export PYTHONUNBUFFERED=1

SMTP_CONFIGURED="$("$PYTHON_BIN" -c '
import os
from dotenv import load_dotenv
load_dotenv(".env")
host = os.getenv("SMTP_HOST", "").strip()
port = os.getenv("SMTP_PORT", "587").strip()
print(f"{host}:{port}" if host else "")
')"

echo "Starting FastAPI backend at http://127.0.0.1:8005"
echo "Frontend UI (built-in): http://127.0.0.1:8005/"
echo "Swagger UI: http://127.0.0.1:8005/docs"
if [ -z "$SMTP_CONFIGURED" ]; then
  echo "Email mode: DEV CONSOLE (OTPs will be printed in this terminal; set SMTP_HOST in .env for real emails)"
else
  echo "Email mode: SMTP (${SMTP_CONFIGURED})"
fi

exec "$PYTHON_BIN" main.py
