"""Tiny fixed-window rate limiter on Redis (protects the paid AI chat endpoint and the log-in)."""
from __future__ import annotations

import logging
import time

import redis
from fastapi import HTTPException

from app.config import settings

log = logging.getLogger(__name__)
_client: redis.Redis | None = None


def _redis() -> redis.Redis:
    global _client
    if _client is None:
        _client = redis.Redis.from_url(settings.redis_url, socket_timeout=1, socket_connect_timeout=1)
    return _client


def hit(bucket: str, limit: int, window_seconds: int,
        message: str = "Too many messages - please wait a few minutes and try again.") -> str | None:
    """Count one hit and raise 429 when `bucket` has more than `limit` in the current window.

    Returns the counter's key, for `take_back` and `clear`.
    If Redis is down the request is allowed (fail open) - availability over strictness."""
    window = int(time.time() // window_seconds)
    key = f"partify:rl:{bucket}:{window}"
    try:
        client = _redis()
        count = client.incr(key)
        if count == 1:
            client.expire(key, window_seconds)
    except redis.RedisError as exc:
        log.warning("rate limiter unavailable: %s", exc)
        return None
    if count > limit:
        raise HTTPException(429, message)
    return key


def take_back(key: str | None) -> None:
    """Uncount one hit."""
    if key:
        try:
            _redis().decr(key)
        except redis.RedisError as exc:
            log.warning("rate limiter unavailable: %s", exc)


def clear(key: str | None) -> None:
    """Start a counter again from zero."""
    if key:
        try:
            _redis().delete(key)
        except redis.RedisError as exc:
            log.warning("rate limiter unavailable: %s", exc)
