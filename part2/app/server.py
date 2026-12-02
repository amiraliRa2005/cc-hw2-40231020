"""Plain-text HTTP API for the lab queue."""

import json
import os
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from time import perf_counter

from app.queue import DatabaseUnavailable, join, take, validate_name


class QueueServer(ThreadingHTTPServer):
    request_queue_size = 512


class QueueHandler(BaseHTTPRequestHandler):
    def respond(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def read_name(self) -> str:
        length = int(self.headers.get("Content-Length", "0"))
        if not 0 < length <= 8192:
            raise ValueError("invalid body")
        payload = json.loads(self.rfile.read(length))
        if not isinstance(payload, dict) or not isinstance(payload.get("name"), str):
            raise ValueError("invalid name")
        return validate_name(payload["name"])

    def db_call(self, operation, action, *args):
        if self.server.metrics is not None:
            return self.server.metrics.observe_db(operation, action, *args)
        return action(*args)

    def dispatch(self, route: str) -> tuple[int, str]:
        if (self.command, route) == ("GET", "/health"):
            return 200, "ok"
        if (self.command, route) == ("POST", "/join"):
            return 200, str(self.db_call("join", self.server.enqueue, self.read_name()))
        if (self.command, route) == ("POST", "/next"):
            return 200, self.db_call("take", self.server.dequeue)
        return 404, "not found"

    def handle_queue_request(self) -> None:
        start = perf_counter()
        metrics = self.server.metrics
        known_routes = {"/health", "/join", "/next"}
        if metrics is not None:
            known_routes.add("/metrics")
        route = self.path if self.path in known_routes else "unknown"
        if metrics is not None and (self.command, route) == ("GET", "/metrics"):
            self.respond(200, metrics.render(), "text/plain; version=0.0.4; charset=utf-8")
            metrics.observe_http(route, self.command, 200, perf_counter() - start)
            return
        try:
            status, text = self.dispatch(route)
        except ValueError:
            status, text = 400, "invalid name"
        except LookupError:
            status, text = 404, "empty"
        except DatabaseUnavailable:
            status, text = 503, "database unavailable"
        self.respond(status, text.encode("utf-8"), "text/plain; charset=utf-8")
        if metrics is not None:
            metrics.observe_http(route, self.command, status, perf_counter() - start)

    do_GET = do_POST = do_HEAD = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = handle_queue_request


def serve(host: str, port: int, data_dir: str) -> None:
    backend = os.environ.get("QUEUE_BACKEND", "file")
    metrics = None
    if backend == "redis":
        from app.redis_queue import RedisQueue

        queue = RedisQueue()
        enqueue, dequeue = queue.join, queue.take
        if os.environ.get("ENABLE_METRICS") == "1":
            from app.monitoring import Metrics

            metrics = Metrics(queue)
    elif backend == "file":
        path = Path(data_dir) / "queue.txt"
        enqueue, dequeue = partial(join, path), partial(take, path)
    else:
        raise ValueError(f"Unknown queue backend: {backend}")

    with QueueServer((host, port), QueueHandler) as server:
        server.enqueue, server.dequeue, server.metrics = enqueue, dequeue, metrics
        server.serve_forever()


def main() -> None:
    # The module entry point must be reachable through Docker's published port.
    port = int(os.environ.get("PORT", "8000"))
    data_dir = os.environ.get("DATA_DIR", "/data")
    serve("0.0.0.0", port, data_dir)


if __name__ == "__main__":
    main()
