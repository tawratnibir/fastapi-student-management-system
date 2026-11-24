#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "Serving frontend at http://127.0.0.1:3000 (API -> http://127.0.0.1:8005/api/v1)"
exec python3 -m http.server 3000 --bind 127.0.0.1
