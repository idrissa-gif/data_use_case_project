"""Storefront through the gateway: public browsing, customer sign-up, ordering, and the limits of a customer token."""
import uuid

import pytest
from conftest import auth

PASSWORD = "integration-pass-1"


@pytest.fixture(scope="module")
def customer(gw):
    r = gw.post("/v1/auth/register", json={"full_name": "Integration Shopper", "email": f"it-{uuid.uuid4().hex[:10]}@example.com", "password": PASSWORD})
    if r.status_code == 404:
        pytest.skip("stack was started before customer accounts existed (rebuild auth, orders, catalog and the gateway)")
    assert r.status_code == 201 and r.json()["role"] == "customer"
    return r.json()


def test_products_are_public_and_expose_no_stock(gw, customer):
    r = gw.get("/v1/shop/products?limit=3")
    assert r.status_code == 200
    items = r.json()["items"]
    assert items and set(items[0]) == {"product_id", "name", "category", "price_cents", "image_url"}


def test_ordering_requires_a_login(gw, customer):
    body = {"items": [{"product_id": "P002", "quantity": 1}]}
    assert gw.post("/v1/shop/orders", json=body, headers={"Idempotency-Key": uuid.uuid4().hex}).status_code == 401


def test_customer_orders_and_sees_only_their_orders(gw, customer):
    h = {**auth(customer["access_token"]), "Idempotency-Key": uuid.uuid4().hex}
    r = gw.post("/v1/shop/orders", json={"items": [{"product_id": "P002", "quantity": 1}]}, headers=h)
    assert r.status_code == 201 and r.json()["status"] in {"paid", "payment_failed"}
    mine = gw.get("/v1/shop/orders", headers=auth(customer["access_token"])).json()
    assert [o["id"] for o in mine] == [r.json()["id"]]


def test_a_customer_token_opens_no_staff_api(gw, customer):
    h = auth(customer["access_token"])
    for path in ("/v1/orders", "/v1/customers", "/v1/graphql", "/v1/inventory"):
        assert gw.get(path, headers=h).status_code == 403, path
    if gw.get("/v1/health/chatbot").status_code == 200:      # the chatbot is optional in the stack
        assert gw.post("/v1/chat", json={"message": "bonjour"}, headers=h).status_code == 403


def test_register_cannot_create_staff_accounts(gw):
    r = gw.post("/v1/auth/register", json={"full_name": "Sneaky", "email": f"it-{uuid.uuid4().hex[:10]}@example.com",
                                           "password": PASSWORD, "role": "admin"})
    if r.status_code == 404:
        pytest.skip("customer accounts not deployed")
    assert r.json()["role"] == "customer"
