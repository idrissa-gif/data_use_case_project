import os

os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("HTTP_RETRIES", "2")

from datetime import datetime, timezone  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.exceptions.errors import Conflict, UpstreamUnavailable  # noqa: E402
from app.main import app  # noqa: E402
from app.models.order import Customer  # noqa: E402
from app.routers.deps import get_order_service  # noqa: E402
from app.security.jwt import issue_token  # noqa: E402
from app.services.order_service import OrderService  # noqa: E402


class FakeRepo:
    def __init__(self):
        self.orders, self.lines, self.keys = {}, {}, {}
        self.customers = {1: Customer(id=1, email="a@example.com", full_name="Customer 1")}

    def ensure_customer(self, cid, email, full_name):
        self.customers.setdefault(cid, Customer(id=cid, email=email, full_name=full_name))

    def customer_exists(self, cid):
        return cid in self.customers

    def list_customers(self, limit, offset):
        return list(self.customers.values())[offset:offset + limit]

    def find_by_idempotency_key(self, key):
        oid = self.keys.get(key)
        return self.orders.get(oid) if oid else None

    def create_pending(self, order, items, key):
        if key in self.keys:
            return False
        order.created_at = datetime.now(timezone.utc)
        self.orders[order.id], self.lines[order.id], self.keys[key] = order, items, order.id
        return True

    def set_status(self, oid, status):
        self.orders[oid].status = status

    def get(self, oid):
        return self.orders.get(oid)

    def items(self, oid):
        return self.lines.get(oid, [])

    def search(self, customer_id, status, limit, offset):
        return [o for o in self.orders.values() if (not status or o.status == status)
                and (not customer_id or o.customer_id == customer_id)][offset:offset + limit]

    def stats(self, hours):
        by = {}
        for o in self.orders.values():
            by[o.status] = by.get(o.status, 0) + 1
        return {"by_status": by, "orders_recent": len(self.orders), "revenue_recent_cents": 0}

    def window_stats(self, minutes):
        return []


class FakeCatalog:
    prices = {"P001": 450, "P002": 1299, "P003": 25000}

    def products(self, ids, rid=None):
        return {i: {"productId": i, "name": i, "priceCents": self.prices[i]} for i in ids if i in self.prices}


class FakeInventory:
    def __init__(self):
        self.calls = []
        self.stock = {"P001": 100, "P002": 1, "P003": 10}
        self.down = False

    def reserve(self, oid, items, rid=None):
        self.calls.append(("reserve", oid))
        if self.down:
            raise UpstreamUnavailable("inventory unavailable", code="inventory_unavailable")
        short = [i for i in items if self.stock[i["product_id"]] < i["quantity"]]
        if short:
            raise Conflict("insufficient stock", code="insufficient_stock", details={"items": short})
        return [{"product_id": i["product_id"], "warehouse_id": 1, "quantity": i["quantity"], "status": "reserved"}
                for i in items]

    def release(self, oid, rid=None):
        self.calls.append(("release", oid))

    def commit(self, oid, rid=None):
        self.calls.append(("commit", oid))


class FakePayments:
    def __init__(self):
        self.down = False

    def charge(self, oid, amount, rid=None):
        if self.down:
            raise UpstreamUnavailable("payments unavailable", code="payments_unavailable")
        return {"status": "failed", "reason": "amount_over_limit"} if amount > 20000 else {"status": "paid"}


class FakePublisher:
    def __init__(self):
        self.events = []

    def publish(self, topic, key, payload):
        self.events.append((topic, key, payload))


@pytest.fixture
def deps():
    return {"repo": FakeRepo(), "catalog": FakeCatalog(), "inventory": FakeInventory(),
            "payments": FakePayments(), "publisher": FakePublisher()}


@pytest.fixture
def client(deps):
    app.dependency_overrides[get_order_service] = lambda: OrderService(**deps)
    yield TestClient(app)
    app.dependency_overrides.clear()


def customer_headers(cid=1_000_001, name="Ada Lovelace", key="key-00000001", sub="ada@example.com"):
    token = issue_token(sub, "customer", extra={"cid": cid, "name": name})
    return {"Authorization": f"Bearer {token}", "Idempotency-Key": key}


def headers(role="service_account", key="key-00000001"):
    h = {"Authorization": f"Bearer {issue_token('tester', role)}"}
    if key:
        h["Idempotency-Key"] = key
    return h
