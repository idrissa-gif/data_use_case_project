"""Shared fixtures for tests that run against a live stack through the gateway (make up, then make test-int).

GATEWAY_URL (default http://localhost:8000) and DEMO_USERS_PASSWORD must match the running stack.
Tests are skipped, not failed, when the gateway is not reachable, so `pytest` stays green offline.
"""
import os
import uuid

import httpx
import pytest

GATEWAY = os.getenv("GATEWAY_URL", "http://localhost:8000")
PASSWORD = os.getenv("DEMO_USERS_PASSWORD", "change_me")


@pytest.fixture(scope="session")
def gw():
    try:
        httpx.get(f"{GATEWAY}/v1/health/auth", timeout=3)
    except httpx.HTTPError:
        pytest.skip(f"gateway not reachable at {GATEWAY} (start the stack with `make up`)")
    with httpx.Client(base_url=GATEWAY, timeout=45) as c:
        yield c


@pytest.fixture(scope="session")
def tokens(gw):
    out = {}
    for user in ("admin", "analyst", "logistics", "catalog", "orders-service"):
        r = gw.post("/v1/auth/login", json={"username": user, "password": PASSWORD})
        assert r.status_code == 200, f"login {user}: {r.text}"
        out[user] = r.json()["access_token"]
    return out


def auth(token, **extra):
    return {"Authorization": f"Bearer {token}", **extra}


def new_key():
    return f"test-{uuid.uuid4()}"


def available(gw, token, product_id):
    rows = gw.get("/v1/inventory", params={"product_id": product_id}, headers=auth(token)).json()
    return sum(r["available"] for r in rows)


def pick_product(gw, tokens, max_unit_cents, min_available):
    """A product whose price and stock suit the scenario (the seeded data comes from a real dataset)."""
    q = "{ products(limit: 200) { items { productId priceCents } } }"
    prices = {p["productId"]: p["priceCents"] for p in
              gw.post("/v1/graphql", json={"query": q}, headers=auth(tokens["analyst"])).json()["data"]["products"]["items"]}
    stock = gw.get("/v1/inventory", params={"limit": 1000}, headers=auth(tokens["analyst"])).json()
    for s in sorted(stock, key=lambda s: -s["available"]):
        price = prices.get(s["product_id"])
        if price and 0 < price <= max_unit_cents and s["available"] >= min_available:
            return s["product_id"], price
    pytest.skip("no product matches the scenario in the seeded data")
