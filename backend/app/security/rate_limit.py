"""Bounded, proxy-aware sliding-window rate limiter for authentication endpoints."""

from __future__ import annotations

import os
import threading
import time
from collections import OrderedDict, deque
from typing import Deque, Set

from fastapi import HTTPException, Request, status

from .audit import log_security_event


def _get_trusted_proxies() -> Set[str]:
    raw = os.getenv("ROGERS_TRUSTED_PROXIES", "")
    return {item.strip() for item in raw.split(",") if item.strip()}


def resolve_client_ip(request: Request) -> str:
    direct_ip = request.client.host if request.client else "unknown"
    trusted = _get_trusted_proxies()
    if trusted and direct_ip in trusted:
        xff = request.headers.get("x-forwarded-for", "")
        first_hop = xff.split(",")[0].strip() if xff else ""
        if first_hop:
            return first_hop[:64]
    return direct_ip[:64]


class SlidingWindowRateLimiter:
    def __init__(
        self,
        max_requests: int = 15,
        window_seconds: int = 60,
        max_buckets: int = 5000,
    ) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.max_buckets = max_buckets
        self._buckets: OrderedDict[str, Deque[float]] = OrderedDict()
        self._lock = threading.Lock()

    def _prune_expired(self, cutoff: float) -> None:
        stale_keys = [
            k for k, dq in self._buckets.items() if not dq or dq[-1] < cutoff
        ]
        for k in stale_keys:
            del self._buckets[k]
        while len(self._buckets) >= self.max_buckets:
            self._buckets.popitem(last=False)

    def check(self, key: str) -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            if key not in self._buckets:
                if len(self._buckets) >= self.max_buckets:
                    self._prune_expired(cutoff)
                self._buckets[key] = deque()
            else:
                self._buckets.move_to_end(key)

            dq = self._buckets[key]
            while dq and dq[0] < cutoff:
                dq.popleft()
            if len(dq) >= self.max_requests:
                log_security_event(
                    "rate_limit_exceeded",
                    outcome="blocked",
                    detail="Authentication rate limit exceeded.",
                    metadata={"bucket": key},
                )
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many authentication requests. Please wait a minute and try again.",
                )
            dq.append(now)

    def bucket_count(self) -> int:
        with self._lock:
            return len(self._buckets)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


auth_rate_limiter = SlidingWindowRateLimiter(
    max_requests=15, window_seconds=60, max_buckets=5000
)


def enforce_auth_rate_limit(request: Request) -> None:
    client_ip = resolve_client_ip(request)
    auth_rate_limiter.check(f"auth:{client_ip}")
