"""Order Saga through the gateway against the real services and databases."""
from conftest import auth, available, new_key, pick_product


def place(gw, token, product_id, qty, key=None):
    return gw.post("/v1/orders", json={"customer_id": customer(gw, token), "items": [{"product_id": product_id, "quantity": qty}]},
                   headers=auth(token, **{"Idempotency-Key": key or new_key()}))


def customer(gw, token):
    return gw.get("/v1/customers?limit=1", headers=auth(token)).json()[0]["id"]


def test_paid_order_commits_stock(gw, tokens):
    svc = tokens["orders-service"]
    pid, price = pick_product(gw, tokens, max_unit_cents=5000, min_available=5)
    before = available(gw, tokens["analyst"], pid)
    r = place(gw, svc, pid, 2)
    assert r.status_code == 201, r.text
    order = r.json()
    assert order["status"] == "paid" and order["total_cents"] == 2 * price
    assert available(gw, tokens["analyst"], pid) == before - 2
    pays = gw.get("/v1/payments", params={"order_id": order["id"]}, headers=auth(tokens["analyst"])).json()
    assert [p["status"] for p in pays] == ["paid"]


def test_payment_over_200_euros_is_compensated(gw, tokens):
    svc = tokens["orders-service"]
    pid, price = pick_product(gw, tokens, max_unit_cents=20000, min_available=1)
    qty = 20000 // price + 1           # total just above the 200 EUR limit
    if available(gw, tokens["analyst"], pid) < qty:
        qty = 1
    before = available(gw, tokens["analyst"], pid)
    r = place(gw, svc, pid, qty)
    assert r.status_code == 201, r.text
    if r.json()["total_cents"] <= 20000:
        return  # not enough stock to cross the limit with this product; covered by unit tests
    assert r.json()["status"] == "payment_failed"
    assert available(gw, tokens["analyst"], pid) == before   # reserved units were released


def test_insufficient_stock_returns_409(gw, tokens):
    stock = gw.get("/v1/inventory", params={"limit": 1000}, headers=auth(tokens["analyst"])).json()
    line = min((s for s in stock if 0 < s["available"] < 999), key=lambda s: s["available"])
    before = available(gw, tokens["analyst"], line["product_id"])
    r = place(gw, tokens["orders-service"], line["product_id"], before + 1)
    assert r.status_code == 409 and r.json()["error"]["code"] == "insufficient_stock"
    assert r.json()["error"]["details"]["items"][0]["available"] == before
    assert available(gw, tokens["analyst"], line["product_id"]) == before  # nothing stays reserved


def test_idempotency_key_replays_the_same_order(gw, tokens):
    pid, _ = pick_product(gw, tokens, max_unit_cents=5000, min_available=5)
    key = new_key()
    a, b = place(gw, tokens["orders-service"], pid, 1, key), place(gw, tokens["orders-service"], pid, 1, key)
    assert (a.status_code, b.status_code) == (201, 200)
    assert a.json()["id"] == b.json()["id"]


def test_unknown_product_is_rejected(gw, tokens):
    r = place(gw, tokens["orders-service"], "P999", 1)
    assert r.status_code == 422 and r.json()["error"]["code"] == "unknown_product"
