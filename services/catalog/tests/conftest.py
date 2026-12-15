import os

os.environ.setdefault("JWT_SECRET", "test-secret")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.exceptions.errors import Conflict  # noqa: E402
from app.main import app  # noqa: E402
from app.routers.graphql import get_catalog_service  # noqa: E402
from app.security.jwt import issue_token  # noqa: E402
from app.services.catalog_service import CatalogService  # noqa: E402


class FakeRepo:
    def __init__(self):
        self.docs = {
            "P001": {"product_id": "P001", "name": "Red Mug", "category": "kitchen", "price_cents": 450,
                     "attributes": {"color": "red", "capacity_ml": 350}},
            "P002": {"product_id": "P002", "name": "Garden Gnome", "category": "garden", "price_cents": 1299,
                     "attributes": {"material": "resin"}},
        }

    def search(self, category, search, min_price, max_price, limit, offset):
        rows = [d for d in self.docs.values() if (not category or d["category"] == category)
                and (not search or search.lower() in d["name"].lower())
                and (min_price is None or d["price_cents"] >= min_price)
                and (max_price is None or d["price_cents"] <= max_price)]
        return rows[offset:offset + limit], len(rows)

    def get(self, pid):
        return self.docs.get(pid)

    def get_many(self, ids):
        return [self.docs[i] for i in ids if i in self.docs]

    def categories(self):
        return sorted({d["category"] for d in self.docs.values()})

    def insert(self, doc):
        if doc["product_id"] in self.docs:
            raise Conflict("product already exists", code="product_exists")
        self.docs[doc["product_id"]] = doc
        return doc

    def update(self, pid, changes):
        if pid not in self.docs:
            return None
        self.docs[pid].update(changes)
        return self.docs[pid]

    def unset(self, pid, field):
        self.docs[pid].pop(field, None)
        return self.docs[pid]

    def delete(self, pid):
        return self.docs.pop(pid, None) is not None


class FakeStore:
    def __init__(self):
        self.files = {}

    def put(self, key, data, content_type):
        self.files[key] = (data, content_type)

    def delete(self, key):
        self.files.pop(key, None)


@pytest.fixture
def store():
    return FakeStore()


@pytest.fixture
def client(store):
    repo = FakeRepo()
    app.dependency_overrides[get_catalog_service] = lambda: CatalogService(repo, store)
    yield TestClient(app)
    app.dependency_overrides.clear()


def gql(client, query, role="analyst", variables=None):
    headers = {"Authorization": f"Bearer {issue_token('tester', role)}"} if role else {}
    return client.post("/v1/graphql", json={"query": query, "variables": variables or {}}, headers=headers)
