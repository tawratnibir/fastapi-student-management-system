#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [ -x ".venv/bin/python" ]; then
  PYTHON_BIN=".venv/bin/python"
else
  PYTHON_BIN="python3"
fi

echo "Serving frontend at http://127.0.0.1:3000 (API -> http://127.0.0.1:8005/api/v1)"
exec "$PYTHON_BIN" -c '
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

INDEX_HTML = Path("index.html").read_bytes()

class ReusableHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True

class FrontendHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(INDEX_HTML)))
            self.end_headers()
            self.wfile.write(INDEX_HTML)
        else:
            self.send_error(404, "Not Found")

ReusableHTTPServer(("127.0.0.1", 3000), FrontendHandler).serve_forever()
'
