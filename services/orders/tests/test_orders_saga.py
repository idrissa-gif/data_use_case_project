from .conftest import headers


def order(client, items, key="key-00000001", customer_id=1, role="service_account"):
    return client.post("/v1/orders", json={"customer_id": customer_id, "items": items}, headers=headers(role, key))


def test_happy_path_reserves_charges_and_commits(client, deps):
    r = order(client, [{"product_id": "P001", "quantity": 2}, {"product_id": "P001", "quantity": 1}])
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "paid" and body["total_cents"] == 3 * 450
    assert [i["quantity"] for i in body["items"]] == [3]  # duplicate lines merged
    assert [c[0] for c in deps["inventory"].calls] == ["reserve", "commit"]
    topic, key, event = deps["publisher"].events[0]
    assert topic == "orders" and key == body["id"] and event["items"][0]["warehouse_id"] == 1


def test_price_comes_from_the_catalog_not_the_client(client):
    r = client.post("/v1/orders", json={"customer_id": 1, "total_cents": 1,
                                         "items": [{"product_id": "P002", "quantity": 1, "unit_cents": 1}]},
                    headers=headers())
    assert r.json()["total_cents"] == 1299


def test_payment_failure_releases_the_stock(client, deps):
    r = order(client, [{"product_id": "P003", "quantity": 1}])  # 250 EUR > 200 EUR limit
    assert r.status_code == 201 and r.json()["status"] == "payment_failed"
    assert [c[0] for c in deps["inventory"].calls] == ["reserve", "release"]


def test_insufficient_stock_cancels_the_order(client, deps):
    r = order(client, [{"product_id": "P002", "quantity": 5}])
    assert r.status_code == 409 and r.json()["error"]["code"] == "insufficient_stock"
    oid = r.json()["error"]["details"]["order_id"]
    assert deps["repo"].orders[oid].status == "cancelled"
    assert deps["publisher"].events == []


def test_payments_down_compensates_and_returns_503(client, deps):
    deps["payments"].down = True
    r = order(client, [{"product_id": "P001", "quantity": 1}])
    assert r.status_code == 503 and r.json()["error"]["code"] == "payments_unavailable"
    assert [c[0] for c in deps["inventory"].calls] == ["reserve", "release"]


def test_inventory_down_returns_503(client, deps):
    deps["inventory"].down = True
    assert order(client, [{"product_id": "P001", "quantity": 1}]).status_code == 503


def test_same_idempotency_key_returns_the_same_order(client, deps):
    a = order(client, [{"product_id": "P001", "quantity": 1}], key="same-key-123")
    b = order(client, [{"product_id": "P001", "quantity": 1}], key="same-key-123")
    assert (a.status_code, b.status_code) == (201, 200)
    assert a.json()["id"] == b.json()["id"]
    assert [c[0] for c in deps["inventory"].calls].count("reserve") == 1


def test_idempotency_key_is_required(client):
    r = client.post("/v1/orders", json={"customer_id": 1, "items": [{"product_id": "P001", "quantity": 1}]},
                    headers=headers(key=None))
    assert r.status_code == 422


def test_unknown_product_and_customer(client):
    r = order(client, [{"product_id": "P999", "quantity": 1}])
    assert r.status_code == 422 and r.json()["error"]["details"]["products"] == ["P999"]
    assert order(client, [{"product_id": "P001", "quantity": 1}], key="other-key-1", customer_id=42).json()["error"]["code"] == "unknown_customer"


def test_rbac(client):
    assert client.post("/v1/orders", json={}, headers={"Idempotency-Key": "abcdefgh"}).status_code == 401
    assert order(client, [{"product_id": "P001", "quantity": 1}], role="analyst").status_code == 403
    assert order(client, [{"product_id": "P001", "quantity": 1}], role="admin").status_code == 201
    assert client.get("/v1/orders", headers=headers("catalog_manager", None)).status_code == 403


def test_read_endpoints(client):
    oid = order(client, [{"product_id": "P001", "quantity": 1}]).json()["id"]
    h = headers("analyst", None)
    assert client.get(f"/v1/orders/{oid}", headers=h).json()["items"][0]["product_id"] == "P001"
    assert client.get("/v1/orders/ORD-NOPE", headers=h).status_code == 404
    assert client.get("/v1/orders?status=paid", headers=h).json()[0]["id"] == oid
    assert client.get("/v1/orders/stats", headers=h).json()["by_status"] == {"paid": 1}
    assert client.get("/v1/customers", headers=h).json() == [{"id": 1, "full_name": "Customer 1"}]
