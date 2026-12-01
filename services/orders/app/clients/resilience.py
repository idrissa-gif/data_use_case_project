"""Resilience for synchronous calls: timeout + bounded retries with backoff + circuit breaker.

Retries are only safe because every downstream call of the Saga is idempotent per order_id.
The breaker stops hammering a service that is down: after N consecutive failures calls fail fast
(503) for `reset_seconds`, then one trial call decides whether to close it again.
"""
import time

from prometheus_client import Gauge

BREAKER_STATE = Gauge("circuit_breaker_open", "1 when the circuit to a downstream service is open", ["target"])


class CircuitOpen(Exception):
    pass


class CircuitBreaker:
    def __init__(self, name: str, threshold: int, reset_seconds: float, clock=time.monotonic):
        self.name, self.threshold, self.reset_seconds, self.clock = name, threshold, reset_seconds, clock
        self.failures = 0
        self.opened_at: float | None = None

    @property
    def state(self) -> str:
        if self.opened_at is None:
            return "closed"
        return "half_open" if self.clock() - self.opened_at >= self.reset_seconds else "open"

    def before_call(self) -> None:
        if self.state == "open":
            raise CircuitOpen(self.name)

    def record_success(self) -> None:
        self.failures, self.opened_at = 0, None
        BREAKER_STATE.labels(self.name).set(0)

    def record_failure(self) -> None:
        self.failures += 1
        if self.state == "half_open" or self.failures >= self.threshold:
            self.opened_at = self.clock()
            BREAKER_STATE.labels(self.name).set(1)
