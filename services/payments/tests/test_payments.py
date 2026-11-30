from .conftest import bearer

SVC = bearer("service_account")


def test_charge_under_limit_is_paid_and_published(client, publisher):
    r = client.post("/v1/payments", json={"order_id": "ORD-1", "amount_cents": 19999}, headers=SVC)
    assert r.status_code == 201 and r.json()["status"] == "paid"
    assert publisher.events[0][0] == "payments" and publisher.events[0][2]["status"] == "paid"


def test_charge_over_200_euros_is_refused(client):
    r = client.post("/v1/payments", json={"order_id": "ORD-2", "amount_cents": 20001}, headers=SVC)
    assert r.status_code == 201
    assert r.json()["status"] == "failed" and r.json()["reason"] == "amount_over_limit"


def test_charge_is_idempotent_per_order(client, publisher):
    a = client.post("/v1/payments", json={"order_id": "ORD-3", "amount_cents": 500}, headers=SVC)
    b = client.post("/v1/payments", json={"order_id": "ORD-3", "amount_cents": 500}, headers=SVC)
    assert a.status_code == 201 and b.status_code == 200
    assert a.json()["id"] == b.json()["id"]
    assert len(publisher.events) == 1  # charged once


def test_amount_must_be_positive_integer_cents(client):
    assert client.post("/v1/payments", json={"order_id": "X", "amount_cents": 0}, headers=SVC).status_code == 422
    assert client.post("/v1/payments", json={"order_id": "X", "amount_cents": 1.5}, headers=SVC).status_code == 422


def test_rbac(client):
    body = {"order_id": "ORD-4", "amount_cents": 100}
    assert client.post("/v1/payments", json=body).status_code == 401
    assert client.post("/v1/payments", json=body, headers=bearer("analyst")).status_code == 403
    assert client.get("/v1/payments", headers=bearer("logistics")).status_code == 403
    assert client.get("/v1/payments", headers=bearer("analyst")).status_code == 200


def test_search_and_get(client):
    client.post("/v1/payments", json={"order_id": "ORD-5", "amount_cents": 100}, headers=SVC)
    client.post("/v1/payments", json={"order_id": "ORD-6", "amount_cents": 99999}, headers=SVC)
    failed = client.get("/v1/payments?status=failed", headers=bearer("analyst")).json()
    assert [p["order_id"] for p in failed] == ["ORD-6"]
    assert client.get("/v1/payments/1", headers=bearer("analyst")).json()["order_id"] == "ORD-5"
    assert client.get("/v1/payments/999", headers=bearer("analyst")).status_code == 404
