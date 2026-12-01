"""
Zero-external-dependency Python 3.11 HTTP Server for SMC BRAIN AI.
Serves the complete SMCBrainApplication API with security headers,
strict CORS allowlist, and clean shutdown.
"""

from __future__ import annotations

import argparse
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from backend.core import SMCBrainApplication


def make_handler(app: SMCBrainApplication):
    class SMCHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args) -> None:
            # Suppress noisy raw logs that might leak query tokens
            return

        def _allowed_origin(self) -> str:
            origin = self.headers.get("Origin", "")
            allowed = {
                o.strip()
                for o in os.environ.get("SMC_ALLOWED_ORIGINS", "http://localhost:3000").split(",")
                if o.strip()
            }
            return origin if origin in allowed else ""

        def _send_response(self, status: int, payload: object) -> None:
            is_text = isinstance(payload, str)
            body = payload.encode("utf-8") if is_text else json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/plain; charset=utf-8" if is_text else "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            origin = self._allowed_origin()
            if origin:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
                self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type, X-MT5-Secret")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self) -> None:
            self._send_response(204, "")

        def _dispatch(self, method: str) -> None:
            parsed = urlparse(self.path)
            query = {k: v[0] for k, v in parse_qs(parsed.query).items() if v}
            content_len = int(self.headers.get("Content-Length", "0") or "0")
            if content_len > 2 * 1024 * 1024:
                self._send_response(413, {"ok": False, "error": "Payload too large"})
                return
            raw_body = self.rfile.read(content_len) if content_len > 0 else b""
            headers = {k: v for k, v in self.headers.items()}
            client_ip = self.headers.get("X-Forwarded-For", self.client_address[0]).split(",")[0].strip()
            status, result = app.handle_request(
                method=method,
                path=parsed.path,
                headers=headers,
                raw_body=raw_body,
                query=query,
                client_ip=client_ip,
            )
            self._send_response(status, result)

        def do_GET(self) -> None:
            self._dispatch("GET")

        def do_POST(self) -> None:
            self._dispatch("POST")

        def do_PUT(self) -> None:
            self._dispatch("PUT")

        def do_DELETE(self) -> None:
            self._dispatch("DELETE")

    return SMCHandler


def run_server(host: str = "127.0.0.1", port: int = 8010, db_path: str | None = None) -> None:
    app = SMCBrainApplication(db_path=db_path)
    server = ThreadingHTTPServer((host, port), make_handler(app))
    actual_port = server.server_address[1]
    print(f"SMC_READY_PORT={actual_port}", flush=True)
    print(f"SMC BRAIN AI Python backend listening on http://{host}:{actual_port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SMC BRAIN AI Backend Server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=int(os.environ.get("SMC_BACKEND_PORT", "8010")))
    parser.add_argument("--db-path", default=None)
    args = parser.parse_args()
    run_server(host=args.host, port=args.port, db_path=args.db_path)
