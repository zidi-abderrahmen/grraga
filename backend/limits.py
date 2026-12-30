"""Per-visitor daily live model call limits."""

from __future__ import annotations

import threading
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Callable, Iterator

from fastapi import Request

DAILY_MODEL_CALL_LIMIT = 5
COMPARE_MODEL_CALLS = 2


def _utc_today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def get_visitor_ip(request: Request) -> str:
    """Return the visitor IP, using Render's X-Forwarded-For proxy header."""
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        first = forwarded.split(",", 1)[0].strip()
        if first:
            return first
    real_ip = request.headers.get("x-real-ip", "").strip()
    if real_ip:
        return real_ip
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


class DailyModelCallLimiter:
    """Thread-safe in-memory daily counter keyed by visitor IP and UTC day."""

    def __init__(
        self,
        limit: int = DAILY_MODEL_CALL_LIMIT,
        today_fn: Callable[[], str] | None = None,
    ) -> None:
        self.limit = limit
        self._today = today_fn or _utc_today
        self._lock = threading.Lock()
        self._used: dict[tuple[str, str], int] = {}

    def _prune(self, day: str) -> None:
        stale = [key for key in self._used if key[0] != day]
        for key in stale:
            del self._used[key]

    def remaining(self, ip: str) -> int:
        day = self._today()
        with self._lock:
            self._prune(day)
            return max(0, self.limit - self._used.get((day, ip), 0))

    def try_reserve(
        self, ip: str, cost: int = 1
    ) -> tuple[Reservation | None, int]:
        day = self._today()
        with self._lock:
            self._prune(day)
            key = (day, ip)
            used = self._used.get(key, 0)
            if used + cost > self.limit:
                return None, max(0, self.limit - used)
            self._used[key] = used + cost
            return (
                Reservation(self, ip, day, cost),
                max(0, self.limit - self._used[key]),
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

    def reset(self) -> None:
        with self._lock:
            self._used.clear()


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
