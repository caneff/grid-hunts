"""PROTOTYPE, throwaway (2026-12-16): serve card.prototype.js where the
loader userscript looks for the bridge, so the installed loader shows the
card variants on the live fork page. Stops the real receiver's port only
while it runs.

    uv run prototype_server.py
"""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/ubahn-bridge.js":
            body = (HERE / "card.prototype.js").read_bytes()
            kind = "text/javascript"
        elif self.path == "/ping":
            body, kind = b'{"ok": true}', "application/json"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


ThreadingHTTPServer(("127.0.0.1", 8765), Handler).serve_forever()
