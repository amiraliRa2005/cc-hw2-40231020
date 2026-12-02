"""Plain-text HTTP API for the lab queue."""

import json
import os
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from app.queue import join, take


class QueueServer(ThreadingHTTPServer):
    request_queue_size = 512


class QueueHandler(BaseHTTPRequestHandler):
    def respond(self, status: int, text: str) -> None:
        body = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_name(self) -> str:
        length = int(self.headers.get("Content-Length", "0"))
        if not 0 < length <= 8192:
            raise ValueError("invalid body")
        payload = json.loads(self.rfile.read(length))
        if not isinstance(payload, dict) or not isinstance(payload.get("name"), str):
            raise ValueError("invalid name")
        return payload["name"]

    def do_GET(self) -> None:
        if self.path == "/health":
            self.respond(200, "ok")
        else:
            self.respond(404, "not found")

    def do_POST(self) -> None:
        if self.path == "/join":
            try:
                ticket = self.server.enqueue(self.read_name())
            except ValueError:
                self.respond(400, "invalid name")
            else:
                self.respond(200, str(ticket))
        elif self.path == "/next":
            try:
                name = self.server.dequeue()
            except LookupError:
                self.respond(404, "empty")
            else:
                self.respond(200, name)
        else:
            self.respond(404, "not found")


def serve(host: str, port: int, data_dir: str) -> None:
    path = Path(data_dir) / "queue.txt"
    with QueueServer((host, port), QueueHandler) as server:
        server.enqueue = partial(join, path)
        server.dequeue = partial(take, path)
        server.serve_forever()


def main() -> None:
    port = int(os.environ.get("PORT", "8000"))
    data_dir = os.environ.get("DATA_DIR", "/data")
    serve("0.0.0.0", port, data_dir)


if __name__ == "__main__":
    main()
