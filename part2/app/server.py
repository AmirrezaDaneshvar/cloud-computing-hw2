"""HTTP API for the lab queue with Prometheus metrics."""

import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)

HTTP_REQUESTS = Counter(
    "http_requests_total",
    "Total number of HTTP requests.",
    ["method", "endpoint", "status"],
)

HTTP_ERRORS = Counter(
    "http_errors_total",
    "Total number of HTTP error responses.",
    ["method", "endpoint", "status"],
)

HTTP_DURATION = Histogram(
    "http_request_duration_seconds",
    "HTTP request processing duration in seconds.",
    ["method", "endpoint"],
)

DB_DURATION = Histogram(
    "db_operation_duration_seconds",
    "Queue backend operation duration in seconds.",
    ["operation"],
)

QUEUE_LENGTH = Gauge(
    "queue_length",
    "Current number of people waiting in the queue.",
)


def serve(
    host: str,
    port: int,
    data_dir: str,
    queue_backend: str = "file",
) -> None:
    if queue_backend == "file":
        from app.queue import join, length, take

        os.makedirs(data_dir, exist_ok=True)
        queue_path = os.path.join(data_dir, "queue.txt")

        def queue_join(name: str) -> int:
            return join(queue_path, name)

        def queue_take() -> str:
            return take(queue_path)

        def queue_length() -> int:
            return length(queue_path)

        def check_health() -> bool:
            return True

    elif queue_backend == "postgres":
        from app.postgres_queue import (
            health,
            initialize,
            join,
            length,
            take,
        )

        initialize()
        queue_join = join
        queue_take = take
        queue_length = length
        check_health = health

    else:
        raise ValueError(f"Unsupported queue backend: {queue_backend}")

    def run_backend_operation(operation: str, callback):
        start_time = time.perf_counter()

        try:
            return callback()
        finally:
            DB_DURATION.labels(operation=operation).observe(
                time.perf_counter() - start_time
            )

    class QueueHandler(BaseHTTPRequestHandler):
        def send_text(self, status: int, body: str) -> None:
            payload = body.encode("utf-8")
            self._response_status = status
            self.send_response(status)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def send_metrics(self) -> None:
            try:
                current_length = run_backend_operation(
                    "length",
                    queue_length,
                )
                QUEUE_LENGTH.set(current_length)
            except Exception:
                pass

            payload = generate_latest()
            self.send_response(200)
            self.send_header("Content-Type", CONTENT_TYPE_LATEST)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self) -> None:
            if self.path == "/metrics":
                self.send_metrics()
                return

            self.process_request("GET")

        def do_POST(self) -> None:
            self.process_request("POST")

        def process_request(self, method: str) -> None:
            endpoint = self.path.split("?", 1)[0]
            if endpoint not in {"/health", "/join", "/next"}:
                endpoint = "other"

            start_time = time.perf_counter()
            self._response_status = 500

            try:
                if method == "GET":
                    self.handle_get()
                else:
                    self.handle_post()
            except Exception:
                self.send_text(500, "internal server error")
            finally:
                status = str(self._response_status)

                HTTP_REQUESTS.labels(
                    method=method,
                    endpoint=endpoint,
                    status=status,
                ).inc()

                if self._response_status >= 400:
                    HTTP_ERRORS.labels(
                        method=method,
                        endpoint=endpoint,
                        status=status,
                    ).inc()

                HTTP_DURATION.labels(
                    method=method,
                    endpoint=endpoint,
                ).observe(time.perf_counter() - start_time)

        def handle_get(self) -> None:
            if self.path == "/health":
                try:
                    if run_backend_operation("health", check_health):
                        self.send_text(200, "ok")
                    else:
                        self.send_text(503, "unhealthy")
                except Exception:
                    self.send_text(503, "unhealthy")
            else:
                self.send_text(404, "not found")

        def handle_post(self) -> None:
            if self.path == "/join":
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    payload = self.rfile.read(length)
                    data = json.loads(payload.decode("utf-8"))

                    if (
                        not isinstance(data, dict)
                        or not isinstance(data.get("name"), str)
                    ):
                        raise TypeError("Invalid name")

                    ticket = run_backend_operation(
                        "join",
                        lambda: queue_join(data["name"]),
                    )
                    self.send_text(200, str(ticket))

                except (
                    TypeError,
                    ValueError,
                    UnicodeDecodeError,
                    json.JSONDecodeError,
                ):
                    self.send_text(400, "invalid name")

            elif self.path == "/next":
                try:
                    name = run_backend_operation("take", queue_take)
                    self.send_text(200, name)
                except LookupError:
                    self.send_text(404, "empty")

            else:
                self.send_text(404, "not found")

        def log_message(self, format: str, *args) -> None:
            print(f"[{self.client_address[0]}] {format % args}")

    server = ThreadingHTTPServer((host, port), QueueHandler)
    print(f"Queue server listening on {host}:{port} ({queue_backend})")
    server.serve_forever()


def main() -> None:
    port = int(os.environ.get("PORT", "8000"))
    data_dir = os.environ.get("DATA_DIR", "/data")
    queue_backend = os.environ.get("QUEUE_BACKEND", "file")
    serve("0.0.0.0", port, data_dir, queue_backend)


if __name__ == "__main__":
    main()
