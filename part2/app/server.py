
"""HTTP API for the lab queue."""

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from app.queue import join, take


def serve(host: str, port: int, data_dir: str) -> None:
    os.makedirs(data_dir, exist_ok=True)
    queue_path = os.path.join(data_dir, "queue.txt")

    class QueueHandler(BaseHTTPRequestHandler):
        def send_text(self, status: int, body: str) -> None:
            payload = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self) -> None:
            if self.path == "/health":
                self.send_text(200, "ok")
            else:
                self.send_text(404, "not found")

        def do_POST(self) -> None:
            if self.path == "/join":
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    payload = self.rfile.read(length)
                    data = json.loads(payload.decode("utf-8"))

                    if not isinstance(data, dict) or not isinstance(data.get("name"), str):
                        raise TypeError("Invalid name")

                    ticket = join(queue_path, data["name"])
                    self.send_text(200, str(ticket))

                except (TypeError, ValueError, UnicodeDecodeError, json.JSONDecodeError):
                    self.send_text(400, "invalid name")

            elif self.path == "/next":
                try:
                    name = take(queue_path)
                    self.send_text(200, name)
                except LookupError:
                    self.send_text(404, "empty")

            else:
                self.send_text(404, "not found")

        def log_message(self, format: str, *args) -> None:
            print(f"[{self.client_address[0]}] {format % args}")

    server = ThreadingHTTPServer((host, port), QueueHandler)
    print(f"Queue server listening on {host}:{port}")
    server.serve_forever()


def main() -> None:
    port = int(os.environ.get("PORT", "8000"))
    data_dir = os.environ.get("DATA_DIR", "/data")
    serve("0.0.0.0", port, data_dir)


if __name__ == "__main__":
    main()

# Rebuild verification: source code modification.
