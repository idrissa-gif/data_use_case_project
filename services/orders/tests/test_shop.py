from .conftest import customer_headers, headers

LINE = {"items": [{"product_id": "P001", "quantity": 2}]}


def test_customer_orders_for_themselves_and_the_customer_row_is_created(client, deps):
    r = client.post("/v1/shop/orders", json=LINE, headers=customer_headers())
    assert r.status_code == 201
    body = r.json()
    assert body["customer_id"] == 1_000_001 and body["status"] == "paid"
    assert deps["repo"].customers[1_000_001].email == "ada@example.com"


def test_the_customer_id_cannot_be_chosen_by_the_client(client):
    r = client.post("/v1/shop/orders", json={**LINE, "customer_id": 1}, headers=customer_headers())
    assert r.json()["customer_id"] == 1_000_001


def test_my_orders_lists_only_my_own(client):
    client.post("/v1/shop/orders", json=LINE, headers=customer_headers(cid=1_000_001, key="key-00000001"))
    client.post("/v1/shop/orders", json=LINE, headers=customer_headers(cid=1_000_002, key="key-00000002", sub="bob@example.com"))
    mine = client.get("/v1/shop/orders", headers=customer_headers(cid=1_000_001)).json()
    assert [o["customer_id"] for o in mine] == [1_000_001]


def test_same_key_from_two_customers_does_not_replay_someone_elses_order(client):
    a = client.post("/v1/shop/orders", json=LINE, headers=customer_headers(cid=1_000_001, key="shared-key-1"))
    b = client.post("/v1/shop/orders", json=LINE, headers=customer_headers(cid=1_000_002, key="shared-key-1", sub="bob@example.com"))
    assert a.json()["id"] != b.json()["id"] and b.json()["customer_id"] == 1_000_002


def test_replaying_my_own_key_returns_the_same_order(client):
    a = client.post("/v1/shop/orders", json=LINE, headers=customer_headers())
    b = client.post("/v1/shop/orders", json=LINE, headers=customer_headers())
    assert b.status_code == 200 and a.json()["id"] == b.json()["id"]


def test_visitors_and_staff_tokens_are_refused(client):
    assert client.post("/v1/shop/orders", json=LINE).status_code == 401
    assert client.post("/v1/shop/orders", json=LINE, headers=headers("analyst")).status_code == 403


def test_a_customer_cannot_use_the_staff_order_api(client):
    h = customer_headers()
    assert client.get("/v1/orders", headers=h).status_code == 403
    assert client.post("/v1/orders", json={"customer_id": 1, "items": LINE["items"]}, headers=h).status_code == 403
