"""Limits how much of the shared AI quota one visitor can use."""

import math
import time
from collections import deque
from ipaddress import ip_address, ip_network

WINDOW_SECONDS = 3600


class TooManyRequests(Exception):
    def __init__(self, what: str, seconds: float):
        minutes = math.ceil(seconds / 60)
        super().__init__(
            f"You've reached the limit for {what} per hour. Try again in {minutes}"
            f" {'minute' if minutes == 1 else 'minutes'}."
        )


class RateLimiter:
    """Counts requests per visitor over the last hour.

    Kept in memory only, so addresses are never stored and a restart clears them.
    """

    def __init__(self, limit: int, what: str, clock=time.monotonic):
        self._limit = limit
        self._what = what  # For the message, such as "questions"
        self._clock = clock
        self._requests: dict[str, deque[float]] = {}

    def add(self, address: str) -> None:
        """Count one request, or raise TooManyRequests if the limit is reached."""
        now = self._clock()
        self._forget_old(now)
        times = self._requests.setdefault(_visitor(address), deque())
        if len(times) >= self._limit:
            raise TooManyRequests(self._what, times[0] + WINDOW_SECONDS - now)
        times.append(now)

    def undo(self, address: str) -> None:
        """Give the last request back, when it failed through no fault of the visitor."""
        times = self._requests.get(_visitor(address))
        if times:
            times.pop()

    def _forget_old(self, now: float) -> None:
        for visitor, times in list(self._requests.items()):
            while times and times[0] <= now - WINDOW_SECONDS:
                times.popleft()
            if not times:
                del self._requests[visitor]


def _visitor(address: str) -> str:
    """One home or phone has a huge range of IPv6 addresses, so count it as one."""
    try:
        if ip_address(address).version == 6:
            return str(ip_network(f"{address}/64", strict=False))
    except ValueError:
        pass
    return address
