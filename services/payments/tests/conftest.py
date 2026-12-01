import os

os.environ.setdefault("JWT_SECRET", "test-secret")

from datetime import datetime, timezone  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.routers.payments import get_payment_service  # noqa: E402
from app.security.jwt import issue_token  # noqa: E402
from app.services.payment_service import PaymentService  # noqa: E402


class FakeRepo:
    def __init__(self):
        self.rows = []

    def get(self, pid):
        return next((p for p in self.rows if p.id == pid), None)

    def find_paid(self, order_id):
        return next((p for p in self.rows if p.order_id == order_id and p.status == "paid"), None)

    def add(self, p):
        p.id, p.created_at = len(self.rows) + 1, datetime.now(timezone.utc)
        self.rows.append(p)
        return p

    def search(self, order_id, status, limit, offset):
        rows = [p for p in self.rows if (not order_id or p.order_id == order_id) and (not status or p.status == status)]
        return rows[offset:offset + limit]


class FakePublisher:
    def __init__(self):
        self.events = []

    def publish(self, topic, key, payload):
        self.events.append((topic, key, payload))


@pytest.fixture
def publisher():
    return FakePublisher()


@pytest.fixture
def client(publisher):
    repo = FakeRepo()
    app.dependency_overrides[get_payment_service] = lambda: PaymentService(repo, publisher)
    yield TestClient(app)
    app.dependency_overrides.clear()


def bearer(role):
    return {"Authorization": f"Bearer {issue_token('tester', role)}"}
