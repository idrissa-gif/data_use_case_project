import logging
import time

import httpx

from app.clients.resilience import CircuitBreaker, CircuitOpen
from app.core.config import get_settings
from app.exceptions.errors import UpstreamUnavailable
from app.security.jwt import issue_token

log = logging.getLogger(__name__)


class ServiceToken:
    """The orders service calls the others as a service_account (least privilege for Saga calls)."""

    def __init__(self):
        self._token, self._issued = None, 0.0

    def get(self) -> str:
        if self._token is None or time.time() - self._issued > 300:
            self._token, self._issued = issue_token("orders-service", "service_account"), time.time()
        return self._token


_token = ServiceToken()


class ServiceClient:
    def __init__(self, name: str, base_url: str, transport: httpx.BaseTransport | None = None, sleep=time.sleep):
        s = get_settings()
        self.name = name
        self.retries = s.http_retries
        self.sleep = sleep
        self.http = httpx.Client(base_url=base_url, timeout=s.http_timeout_seconds, transport=transport)
        self.breaker = CircuitBreaker(name, s.breaker_failure_threshold, s.breaker_reset_seconds)

    def request(self, method: str, path: str, json=None, request_id: str | None = None) -> httpx.Response:
        """Returns the response for 2xx/4xx; raises UpstreamUnavailable on timeouts, 5xx or open circuit."""
        try:
            self.breaker.before_call()
        except CircuitOpen as exc:
            raise UpstreamUnavailable(f"{self.name} unavailable (circuit open)", code=f"{self.name}_unavailable") from exc
        headers = {"Authorization": f"Bearer {_token.get()}"}
        if request_id:
            headers["X-Request-ID"] = request_id
        last = None
        for attempt in range(self.retries + 1):
            try:
                r = self.http.request(method, path, json=json, headers=headers)
                if r.status_code < 500:
                    self.breaker.record_success()
                    return r
                last = f"HTTP {r.status_code}"
            except httpx.TransportError as exc:  # connect error, timeout...
                last = repr(exc)
            self.breaker.record_failure()
            log.warning("%s %s %s failed (attempt %d): %s", self.name, method, path, attempt + 1, last)
            if attempt < self.retries and self.breaker.state == "closed":
                self.sleep(0.2 * 2 ** attempt)
            else:
                break
        raise UpstreamUnavailable(f"{self.name} unavailable: {last}", code=f"{self.name}_unavailable")
