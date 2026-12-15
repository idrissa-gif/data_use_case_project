import json
import os

os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("LLM_ENABLED", "false")

import httpx  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.routers import chat  # noqa: E402
from app.security.jwt import issue_token  # noqa: E402
from app.services.chat_service import ChatService  # noqa: E402
from app.tools.clients import Downstream  # noqa: E402
from app.tools.handlers import Tools  # noqa: E402

PRODUCTS = [
    {"productId": "P001", "name": "RED MUG", "category": "kitchen", "priceCents": 450, "attributes": {"color": "red"}},
    {"productId": "P002", "name": "GARDEN GNOME", "category": "garden", "priceCents": 1299, "attributes": {}},
]


class FakePlatform:
    """Plays the catalog, orders and inventory services; records who called what with which token."""

    def __init__(self):
        self.calls = []
        self.forbidden_roles_for = {}   # path prefix -> roles refused

    def __call__(self, request: httpx.Request) -> httpx.Response:
        token = request.headers["authorization"].removeprefix("Bearer ")
        import jwt
        role = jwt.decode(token, "test-secret", algorithms=["HS256"], options={"verify_aud": False})["role"]
        path = request.url.path
        self.calls.append((request.method, path, role))
        for prefix, roles in self.forbidden_roles_for.items():
            if path.startswith(prefix) and role in roles:
                return httpx.Response(403, json={"error": {"code": "forbidden"}})
        if path == "/v1/graphql":
            body = json.loads(request.content)
            q, v = body["query"], body["variables"]
            if "categories" in q and "products" not in q:
                return httpx.Response(200, json={"data": {"categories": ["garden", "kitchen"]}})
            if "product(" in q:
                p = next((p for p in PRODUCTS if p["productId"] == v["id"]), None)
                return httpx.Response(200, json={"data": {"product": p}})
            items = [p for p in PRODUCTS if (not v.get("search") or v["search"].lower() in p["name"].lower())
                     and (not v.get("category") or p["category"] == v["category"])
                     and (v.get("max") is None or p["priceCents"] <= v["max"])]
            return httpx.Response(200, json={"data": {"products": {"total": len(items), "items": items}}})
        if path == "/v1/inventory":
            pid = request.url.params.get("product_id")
            rows = [{"product_id": pid, "warehouse_id": 1, "quantity": 20, "reserved": 2, "available": 18, "reorder_level": 10}]
            if pid == "P002":
                rows = [{"product_id": pid, "warehouse_id": 1, "quantity": 0, "reserved": 0, "available": 0, "reorder_level": 10}]
            if request.url.params.get("low_only"):
                rows = [{"product_id": "P002", "warehouse_id": 3, "quantity": 4, "reserved": 0, "available": 4, "reorder_level": 10}]
            return httpx.Response(200, json=rows)
        if path.startswith("/v1/orders/ORD-"):
            if path.endswith("ORD-1"):
                return httpx.Response(200, json={"id": "ORD-1", "customer_id": 42, "status": "paid", "total_cents": 2500,
                                                 "created_at": "2025-11-20T10:00:00", "items": [
                                                     {"line_no": 1, "product_id": "P001", "quantity": 2, "unit_cents": 450}]})
            return httpx.Response(404, json={"error": {"code": "not_found"}})
        if path == "/v1/orders/stats":
            return httpx.Response(200, json={"by_status": {"paid": 7}, "hours": 24, "orders_recent": 7,
                                             "revenue_recent_cents": 123456, "windows": []})
        return httpx.Response(404, json={})


class FakeLLM:
    def __init__(self, reply=None, ready=True):
        self.model_name = "fake-model"
        self.reply, self.ready, self.state, self.error = reply, ready, "ready" if ready else "loading", None
        self.prompts = []

    def generate(self, system, user):
        self.prompts.append((system, user))
        return self.reply if self.ready else None

    def start(self):
        pass


@pytest.fixture
def platform():
    return FakePlatform()


@pytest.fixture
def llm():
    return FakeLLM(reply=None, ready=False)


@pytest.fixture
def client(platform, llm):
    svc = ChatService(Tools(Downstream(httpx.MockTransport(platform))), llm)
    app.dependency_overrides[chat.get_chat_service] = lambda: svc
    app.dependency_overrides[chat.get_engine] = lambda: llm
    yield TestClient(app)
    app.dependency_overrides.clear()


def auth(role="analyst"):
    return {"Authorization": f"Bearer {issue_token('tester', role)}"}
