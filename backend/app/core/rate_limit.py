"""
Lightweight in-memory sliding-window rate limiter & brute-force guard for auth endpoints.

Note: Single-process memory store. For multi-worker or multi-replica deployments,
back this with Redis or a shared gateway rate limiter (e.g. Nginx/Cloudflare).
"""
import collections
import threading
import time
from typing import Deque, Dict, Tuple

_lock = threading.Lock()
_buckets: Dict[str, Deque[float]] = {}


def check_rate_limit(key: str, max_requests: int, window_seconds: int) -> Tuple[bool, int]:
    """Record an event under `key`. Returns (allowed, retry_after_seconds)."""
    now = time.monotonic()
    cutoff = now - window_seconds
    with _lock:
        dq = _buckets.get(key)
        if dq is None:
            dq = collections.deque()
            _buckets[key] = dq
        while dq and dq[0] <= cutoff:
            dq.popleft()
        if len(dq) >= max_requests:
            retry_after = max(1, int(dq[0] + window_seconds - now) + 1)
            return False, retry_after
        dq.append(now)
        return True, 0


def count_events(key: str, window_seconds: int) -> int:
    now = time.monotonic()
    cutoff = now - window_seconds
    with _lock:
        dq = _buckets.get(key)
        if not dq:
            return 0
        while dq and dq[0] <= cutoff:
            dq.popleft()
        return len(dq)


def record_event(key: str, window_seconds: int) -> None:
    now = time.monotonic()
    cutoff = now - window_seconds
    with _lock:
        dq = _buckets.setdefault(key, collections.deque())
        while dq and dq[0] <= cutoff:
            dq.popleft()
        dq.append(now)


def clear_key(key: str) -> None:
    with _lock:
        _buckets.pop(key, None)


def reset_all() -> None:
    with _lock:
        _buckets.clear()
