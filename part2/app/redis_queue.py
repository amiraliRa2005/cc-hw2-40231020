"""Shared FIFO backed by a Redis list."""

import os

from redis import Redis
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.retry import Retry

from app.queue import DatabaseUnavailable, validate_name


class RedisQueue:
    def __init__(self) -> None:
        self.key = os.environ.get("REDIS_QUEUE_KEY", "lab-queue")
        self.client = Redis(
            host=os.environ.get("REDIS_HOST", "db"),
            port=int(os.environ.get("REDIS_PORT", "6379")),
            password=os.environ.get("REDIS_PASSWORD") or None,
            socket_connect_timeout=1,
            socket_timeout=2,
            retry=Retry(NoBackoff(), 0),
            decode_responses=True,
        )

    def command(self, operation, *args):
        try:
            return operation(*args)
        except RedisError as error:
            raise DatabaseUnavailable from error

    def join(self, name: str) -> int:
        return self.command(self.client.rpush, self.key, validate_name(name))

    def take(self) -> str:
        name = self.command(self.client.lpop, self.key)
        if name is None:
            raise LookupError("empty")
        return name

    def length(self) -> int:
        return self.command(self.client.llen, self.key)
