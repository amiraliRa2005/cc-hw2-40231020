"""Prometheus measurements for one application replica."""

from time import perf_counter

from prometheus_client import (
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
)
from prometheus_client.core import GaugeMetricFamily

from app.queue import DatabaseUnavailable


class QueueLength:
    def __init__(self, backend) -> None:
        self.backend = backend

    def collect(self):
        try:
            length = self.backend.length()
        except DatabaseUnavailable:
            return
        yield GaugeMetricFamily("lab_queue_length", "Shared Redis list length", value=length)


class Metrics:
    def __init__(self, backend) -> None:
        self.registry = CollectorRegistry()
        self.registry.register(QueueLength(backend))
        self.requests = Counter(
            "http_requests_total", "HTTP responses", ["route", "method", "status"],
            registry=self.registry,
        )
        self.errors = Counter(
            "http_errors_total", "HTTP error responses", ["route", "method", "status"],
            registry=self.registry,
        )
        self.duration = Histogram(
            "http_request_duration_seconds", "HTTP response time", ["route", "method"],
            buckets=(0.001, 0.0025, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
            registry=self.registry,
        )
        self.db_duration = Histogram(
            "db_operation_duration_seconds", "Redis queue operation time",
            ["operation", "result"], registry=self.registry,
        )

    def observe_http(self, route, method, status, duration) -> None:
        self.requests.labels(route, method, str(status)).inc()
        self.duration.labels(route, method).observe(duration)
        if status >= 400:
            self.errors.labels(route, method, str(status)).inc()

    def observe_db(self, operation, action, *args):
        start = perf_counter()
        result = "ok"
        try:
            return action(*args)
        except DatabaseUnavailable:
            result = "unavailable"
            raise
        except LookupError:
            result = "empty"
            raise
        finally:
            self.db_duration.labels(operation, result).observe(perf_counter() - start)

    def render(self) -> bytes:
        return generate_latest(self.registry)
