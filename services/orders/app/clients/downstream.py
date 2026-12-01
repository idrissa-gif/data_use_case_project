"""Typed clients for the catalog (GraphQL), inventory and payments (REST) services."""
from app.clients.base import ServiceClient
from app.core.config import get_settings
from app.exceptions.errors import AppError, Conflict, NotFound, Unprocessable, UpstreamUnavailable

_ERRORS = {404: NotFound, 409: Conflict, 422: Unprocessable}


def _raise_for(r, service: str):
    """Downstream business errors keep their code (e.g. insufficient_stock) so the caller sees the real reason."""
    if r.status_code < 400:
        return
    try:
        err = r.json()["error"]
    except Exception:
        err = {"code": f"{service}_error", "message": r.text[:200]}
    cls = _ERRORS.get(r.status_code, AppError)
    raise cls(err.get("message"), details=err.get("details"), code=err.get("code"))


class CatalogClient(ServiceClient):
    QUERY = "query($ids: [String!]!) { productsByIds(ids: $ids) { productId name priceCents } }"

    def __init__(self, transport=None, **kw):
        super().__init__("catalog", get_settings().catalog_url, transport, **kw)

    def products(self, ids: list[str], request_id=None) -> dict[str, dict]:
        r = self.request("POST", "/v1/graphql", {"query": self.QUERY, "variables": {"ids": ids}}, request_id)
        _raise_for(r, "catalog")
        body = r.json()
        if body.get("errors"):
            raise UpstreamUnavailable(f"catalog error: {body['errors'][0].get('message')}", code="catalog_error")
        return {p["productId"]: p for p in body["data"]["productsByIds"]}


class InventoryClient(ServiceClient):
    def __init__(self, transport=None, **kw):
        super().__init__("inventory", get_settings().inventory_url, transport, **kw)

    def reserve(self, order_id: str, items: list[dict], request_id=None) -> list[dict]:
        r = self.request("POST", "/v1/inventory/reservations", {"order_id": order_id, "items": items}, request_id)
        _raise_for(r, "inventory")
        return r.json()["items"]

    def release(self, order_id: str, request_id=None) -> None:
        _raise_for(self.request("POST", f"/v1/inventory/reservations/{order_id}/release", None, request_id), "inventory")

    def commit(self, order_id: str, request_id=None) -> None:
        _raise_for(self.request("POST", f"/v1/inventory/reservations/{order_id}/commit", None, request_id), "inventory")


class PaymentsClient(ServiceClient):
    def __init__(self, transport=None, **kw):
        super().__init__("payments", get_settings().payments_url, transport, **kw)

    def charge(self, order_id: str, amount_cents: int, request_id=None) -> dict:
        r = self.request("POST", "/v1/payments", {"order_id": order_id, "amount_cents": amount_cents}, request_id)
        _raise_for(r, "payments")
        return r.json()
