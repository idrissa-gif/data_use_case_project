import copy
import os

os.environ.setdefault("JWT_SECRET", "test-secret")

from datetime import datetime, timezone  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.models.inventory import Stock  # noqa: E402
from app.routers.deps import get_analytics, get_inventory_service  # noqa: E402
from app.security.jwt import issue_token  # noqa: E402
from app.services.inventory_service import InventoryService  # noqa: E402


class FakeStockRepo:
    """In-memory repository with transaction semantics (rollback restores the last committed state)."""

    def __init__(self, stock):
        self.stock = {(s.product_id, s.warehouse_id): s for s in stock}
        self.res = {}
        self._snapshot()

    def _snapshot(self):
        self._saved = copy.deepcopy((self.stock, self.res))

    def search(self, product_id, warehouse_id, low_only, limit, offset):
        rows = [s for s in self.stock.values() if (not product_id or s.product_id == product_id)
                and (not warehouse_id or s.warehouse_id == warehouse_id)
                and (not low_only or s.available <= s.reorder_level)]
        return rows[offset:offset + limit]

    def get(self, product_id, warehouse_id, lock=False):
        return self.stock.get((product_id, warehouse_id))

    def lock_product(self, product_id):
        return sorted((s for s in self.stock.values() if s.product_id == product_id), key=lambda s: -s.available)

    def reservations(self, order_id, lock=False):
        return sorted((r for (o, _), r in self.res.items() if o == order_id), key=lambda r: r.product_id)

    def add_reservation(self, r):
        self.res[(r.order_id, r.product_id)] = r

    def commit(self):
        self._snapshot()

    def rollback(self):
        self.stock, self.res = copy.deepcopy(self._saved)


class FakeAnalytics:
    def alerts(self, kind, since_minutes, limit):
        rows = [{"id": 1, "kind": "stock_out_risk", "severity": "critical", "subject": "P001/1",
                 "detail": {"stock_left": 3}, "window_start": None, "created_at": datetime.now(timezone.utc)},
                {"id": 2, "kind": "abandoned_cart", "severity": "info", "subject": "S1",
                 "detail": {}, "window_start": None, "created_at": datetime.now(timezone.utc)}]
        return [r for r in rows if not kind or r["kind"] == kind][:limit]

    def alert_counts(self, since_minutes):
        return {"stock_out_risk": 1, "abandoned_cart": 1}

    def projections(self, limit):
        return []

    def warehouse_fill(self):
        return [{"warehouse_id": 4, "name": "WH-Marseille", "city": "Marseille", "capacity_units": 100,
                 "units_stored": 93, "fill_rate_pct": 93.0, "status": "saturation"}]


class FakePublisher:
    def __init__(self):
        self.events = []

    def publish(self, topic, key, payload):
        self.events.append((topic, key, payload))


def make_stock():
    return [Stock(product_id="P001", warehouse_id=1, quantity=10, reserved=0, reorder_level=2),
            Stock(product_id="P001", warehouse_id=2, quantity=4, reserved=0, reorder_level=2),
            Stock(product_id="P002", warehouse_id=1, quantity=5, reserved=0, reorder_level=5)]


@pytest.fixture
def repo():
    return FakeStockRepo(make_stock())


@pytest.fixture
def publisher():
    return FakePublisher()


@pytest.fixture
def svc(repo, publisher):
    return InventoryService(repo, publisher)


@pytest.fixture
def client(svc):
    app.dependency_overrides[get_inventory_service] = lambda: svc
    app.dependency_overrides[get_analytics] = lambda: FakeAnalytics()
    yield TestClient(app)
    app.dependency_overrides.clear()


def bearer(role):
    return {"Authorization": f"Bearer {issue_token('tester', role)}"}
