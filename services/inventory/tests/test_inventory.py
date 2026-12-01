import pytest

from app.exceptions.errors import Conflict, Unprocessable

from .conftest import bearer

SVC = bearer("service_account")


def test_reserve_picks_the_warehouse_with_enough_stock(svc, repo):
    rows = svc.reserve("O1", [("P001", 6), ("P002", 2)])
    assert {(r.product_id, r.warehouse_id, r.quantity) for r in rows} == {("P001", 1, 6), ("P002", 1, 2)}
    assert repo.get("P001", 1).reserved == 6 and repo.get("P001", 1).available == 4


def test_reserve_is_all_or_nothing(svc, repo):
    with pytest.raises(Conflict) as e:
        svc.reserve("O2", [("P001", 1), ("P002", 50)])
    assert e.value.code == "insufficient_stock"
    assert e.value.details["items"] == [{"product_id": "P002", "requested": 50, "available": 5}]
    assert repo.get("P001", 1).reserved == 0  # the P001 line was rolled back


def test_unknown_product(svc):
    with pytest.raises(Unprocessable):
        svc.reserve("O3", [("NOPE", 1)])


def test_reserve_is_idempotent(svc, repo):
    svc.reserve("O4", [("P002", 3)])
    svc.reserve("O4", [("P002", 3)])
    assert repo.get("P002", 1).reserved == 3


def test_release_compensates(svc, repo):
    svc.reserve("O5", [("P001", 5)])
    svc.release("O5")
    svc.release("O5")  # idempotent
    assert repo.get("P001", 1).reserved == 0 and repo.get("P001", 1).quantity == 10
    with pytest.raises(Conflict):
        svc.reserve("O5", [("P001", 5)])  # a released order cannot be reserved again


def test_commit_removes_units_and_publishes_stock_event(svc, repo, publisher):
    svc.reserve("O6", [("P001", 3)])
    svc.commit("O6")
    s = repo.get("P001", 1)
    assert (s.quantity, s.reserved) == (7, 0)
    assert publisher.events == [("stock", "1", {"warehouse_id": 1, "product_id": "P001", "delta": -3})]
    with pytest.raises(Conflict):
        svc.release("O6")


def test_reservation_endpoints(client):
    r = client.post("/v1/inventory/reservations", json={"order_id": "O7", "items": [{"product_id": "P001", "quantity": 2}]},
                    headers=SVC)
    assert r.status_code == 201 and r.json()["items"][0]["status"] == "reserved"
    r = client.post("/v1/inventory/reservations", json={"order_id": "O8", "items": [{"product_id": "P002", "quantity": 99}]},
                    headers=SVC)
    assert r.status_code == 409 and r.json()["error"]["code"] == "insufficient_stock"
    assert client.post("/v1/inventory/reservations/O7/commit", headers=SVC).json()["items"][0]["status"] == "committed"
    assert client.post("/v1/inventory/reservations/NOPE/release", headers=SVC).status_code == 404


def test_rbac_on_inventory(client):
    body = {"order_id": "O9", "items": [{"product_id": "P001", "quantity": 1}]}
    assert client.post("/v1/inventory/reservations", json=body).status_code == 401
    assert client.post("/v1/inventory/reservations", json=body, headers=bearer("logistics")).status_code == 403
    assert client.get("/v1/inventory", headers=bearer("analyst")).status_code == 200
    assert client.patch("/v1/inventory/P001/1", json={"delta": 5}, headers=bearer("analyst")).status_code == 403


def test_adjust_stock(client):
    h = bearer("logistics")
    assert client.patch("/v1/inventory/P001/1", json={"delta": 5}, headers=h).json()["quantity"] == 15
    assert client.patch("/v1/inventory/P001/1", json={"delta": 0}, headers=h).status_code == 400
    client.post("/v1/inventory/reservations", json={"order_id": "O10", "items": [{"product_id": "P002", "quantity": 5}]},
                headers=SVC)
    r = client.patch("/v1/inventory/P002/1", json={"delta": -1}, headers=h)
    assert r.status_code == 409 and r.json()["error"]["code"] == "below_reserved"


def test_low_stock_filter(client):
    low = client.get("/v1/inventory?low_only=true", headers=bearer("logistics")).json()
    assert [(s["product_id"], s["warehouse_id"]) for s in low] == [("P002", 1)]


def test_dashboard_endpoints(client):
    h = bearer("analyst")
    assert client.get("/v1/warehouses", headers=h).json()[0]["status"] == "saturation"
    assert [a["kind"] for a in client.get("/v1/alerts?kind=stock_out_risk", headers=h).json()] == ["stock_out_risk"]
    assert client.get("/v1/alerts/summary", headers=h).json()["counts"]["abandoned_cart"] == 1
    assert client.get("/v1/alerts", headers=SVC).status_code == 403
