"""Calls to the existing services. The chatbot owns no data: every fact comes from these APIs.

Staff mode forwards the caller's own JWT, so each downstream service applies the RBAC matrix to the
person asking (a logistics user cannot read payments through the bot). Customer mode has no token of its
own and uses a service_account token that is only ever used for the few read calls below.
"""
import logging
from dataclasses import dataclass

import httpx

from app.core.config import get_settings
from app.exceptions.errors import Forbidden, NotFound, Unauthorized, UpstreamUnavailable

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Caller:
    token: str
    role: str
    mode: str  # staff | customer
    request_id: str | None = None


class Downstream:
    def __init__(self, transport: httpx.BaseTransport | None = None):
        s = get_settings()
        self.urls = {"catalog": s.catalog_url, "orders": s.orders_url, "inventory": s.inventory_url}
        self.http = httpx.Client(timeout=s.http_timeout_seconds, transport=transport)

    def _send(self, method: str, service: str, path: str, caller: Caller, **kw):
        headers = {"Authorization": f"Bearer {caller.token}"}
        if caller.request_id:
            headers["X-Request-ID"] = caller.request_id
        try:
            r = self.http.request(method, self.urls[service] + path, headers=headers, **kw)
        except httpx.HTTPError as exc:
            log.warning("%s unreachable: %s", service, exc)
            raise UpstreamUnavailable(f"{service} service unavailable") from exc
        if r.status_code == 401:
            raise Unauthorized("token rejected by " + service)
        if r.status_code == 403:
            raise Forbidden(f"role '{caller.role}' cannot read {service} data")
        if r.status_code == 404:
            raise NotFound(f"{service}: not found")
        if r.status_code >= 500:
            raise UpstreamUnavailable(f"{service} service error")
        r.raise_for_status()
        return r.json()

    def get(self, service: str, path: str, caller: Caller, params: dict | None = None):
        return self._send("GET", service, path, caller, params=params)

    def graphql(self, query: str, variables: dict, caller: Caller) -> dict:
        body = self._send("POST", "catalog", "/v1/graphql", caller, json={"query": query, "variables": variables})
        if body.get("errors"):
            code = (body["errors"][0].get("extensions") or {}).get("code", "")
            if code in {"forbidden", "unauthorized"}:
                raise Forbidden(f"role '{caller.role}' cannot read catalog data")
            raise UpstreamUnavailable("catalog query failed")
        return body["data"]
