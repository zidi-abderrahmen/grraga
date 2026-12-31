"""Per-visitor daily live model call limits."""

from __future__ import annotations

import ipaddress
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Callable, Iterator

from fastapi import Request

DAILY_MODEL_CALL_LIMIT = 5
COMPARE_MODEL_CALLS = 2
# Safety net: cap total live model calls across all visitors per UTC day.
# At ~2,600 tokens per question, ~200K daily tokens allows roughly 75 calls.
GLOBAL_DAILY_MODEL_CALL_LIMIT = 75


def _is_valid_ip(value: str) -> bool:
    try:
        ipaddress.ip_address(value)
        return True
    except ValueError:
        return False


def _utc_today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def get_visitor_ip(request: Request) -> str:
    """Return the visitor IP for rate limiting.

    Cloudflare sets CF-Connecting-IP to the real client IP; it is trustworthy
    because only Cloudflare can set it. X-Forwarded-For is client-written and
    is never consulted. Falls back to the socket peer address.
    """
    cf_ip = request.headers.get("cf-connecting-ip", "").strip()
    if cf_ip and _is_valid_ip(cf_ip):
        return cf_ip
    client = getattr(request, "client", None)
    host = getattr(client, "host", None) if client is not None else None
    if isinstance(host, str) and host.strip():
        return host.strip()
    return "unknown"


class Reservation:
    """Model calls reserved for one request, with refunds for unused calls."""

    def __init__(
        self,
        limiter: "DailyModelCallLimiter",
        ip: str,
        day: str,
        cost: int,
    ) -> None:
        self._limiter = limiter
        self.ip = ip
        self.day = day
        self.cost = cost
        self.model_calls = 0
        self._finished = False
        self._lock = threading.Lock()

    def record_model_call(self) -> None:
        with self._lock:
            if not self._finished:
                self.model_calls += 1

    def finalize(self) -> None:
        with self._lock:
            if self._finished:
                return
            self._finished = True
            unused = max(0, self.cost - min(self.cost, self.model_calls))
        self._limiter._refund(self.ip, self.day, unused)
        self._limiter._refund_global(self.day, unused)


class DailyModelCallLimiter:
    """Thread-safe in-memory daily counter with per-IP and global caps."""

    def __init__(
        self,
        limit: int = DAILY_MODEL_CALL_LIMIT,
        global_limit: int = GLOBAL_DAILY_MODEL_CALL_LIMIT,
        today_fn: Callable[[], str] | None = None,
    ) -> None:
        self.limit = limit
        self.global_limit = global_limit
        self._today = today_fn or _utc_today
        self._lock = threading.Lock()
        self._used: dict[tuple[str, str], int] = {}
        self._global_used: dict[str, int] = {}

    def _prune(self, day: str) -> None:
        stale = [key for key in self._used if key[0] != day]
        for key in stale:
            del self._used[key]
        stale_global = [d for d in self._global_used if d != day]
        for d in stale_global:
            del self._global_used[d]

    def remaining(self, ip: str) -> int:
        day = self._today()
        with self._lock:
            self._prune(day)
            return max(0, self.limit - self._used.get((day, ip), 0))

    def quota(self, ip: str) -> tuple[int, int, int]:
        """Return (used, limit, remaining) for this visitor's UTC day."""
        day = self._today()
        with self._lock:
            self._prune(day)
            used = self._used.get((day, ip), 0)
            return used, self.limit, max(0, self.limit - used)

    def global_remaining(self) -> int:
        day = self._today()
        with self._lock:
            self._prune(day)
            return max(0, self.global_limit - self._global_used.get(day, 0))

    def try_reserve(
        self, ip: str, cost: int = 1
    ) -> tuple["Reservation | None", int, str | None]:
        day = self._today()
        with self._lock:
            self._prune(day)
            global_used = self._global_used.get(day, 0)
            if global_used + cost > self.global_limit:
                return (
                    None,
                    max(0, self.limit - self._used.get((day, ip), 0)),
                    "global",
                )
            key = (day, ip)
            used = self._used.get(key, 0)
            if used + cost > self.limit:
                return None, max(0, self.limit - used), "per_ip"
            self._used[key] = used + cost
            self._global_used[day] = global_used + cost
            return (
                Reservation(self, ip, day, cost),
                max(0, self.limit - self._used[key]),
                None,
            )

    def _refund(self, ip: str, day: str, count: int) -> None:
        if count <= 0:
            return
        with self._lock:
            key = (day, ip)
            current = self._used.get(key, 0)
            if current <= count:
                self._used.pop(key, None)
            else:
                self._used[key] = current - count

    def _refund_global(self, day: str, count: int) -> None:
        if count <= 0:
            return
        with self._lock:
            current = self._global_used.get(day, 0)
            if current <= count:
                self._global_used.pop(day, None)
            else:
                self._global_used[day] = current - count

    def reset(self) -> None:
        with self._lock:
            self._used.clear()
            self._global_used.clear()


limiter = DailyModelCallLimiter()
_current_reservation: ContextVar[Reservation | None] = ContextVar(
    "daily_model_call_reservation", default=None
)


@contextmanager
def reservation_scope(reservation: Reservation) -> Iterator[None]:
    token = _current_reservation.set(reservation)
    try:
        yield
    finally:
        _current_reservation.reset(token)


def record_model_call() -> None:
    reservation = _current_reservation.get()
    if reservation is not None:
        reservation.record_model_call()
