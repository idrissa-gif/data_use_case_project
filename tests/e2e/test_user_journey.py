"""End-to-end journey across roles, exactly as the frontend does it (every call through the gateway)."""
from conftest import auth, available, new_key, pick_product


def test_journey(gw, tokens):
    # 1. catalog manager raises a price; analysts see it
    pid, price = pick_product(gw, tokens, max_unit_cents=4000, min_available=10)
    new_price = price + 1
    m = 'mutation($id: String!, $p: Int!) { updateProduct(productId: $id, input: {priceCents: $p}) { priceCents } }'
    r = gw.post("/v1/graphql", json={"query": m, "variables": {"id": pid, "p": new_price}}, headers=auth(tokens["catalog"]))
    assert r.json()["data"]["updateProduct"]["priceCents"] == new_price

    # 2. logistics receives a delivery for that product
    line = gw.get("/v1/inventory", params={"product_id": pid}, headers=auth(tokens["logistics"])).json()[0]
    r = gw.patch(f"/v1/inventory/{pid}/{line['warehouse_id']}", json={"delta": 10}, headers=auth(tokens["logistics"]))
    assert r.status_code == 200 and r.json()["quantity"] == line["quantity"] + 10
    stock = available(gw, tokens["analyst"], pid)

    # 3. admin places an order from the UI: priced from the catalog, stock committed
    cust = gw.get("/v1/customers?limit=1", headers=auth(tokens["admin"])).json()[0]["id"]
    r = gw.post("/v1/orders", json={"customer_id": cust, "items": [{"product_id": pid, "quantity": 3}]},
                headers=auth(tokens["admin"], **{"Idempotency-Key": new_key()}))
    assert r.status_code == 201 and r.json()["status"] == "paid"
    order = r.json()
    assert order["total_cents"] == 3 * new_price
    assert available(gw, tokens["analyst"], pid) == stock - 3

    # 4. analyst finds it in the history and in the stats; logistics sees warehouses
    assert gw.get(f"/v1/orders/{order['id']}", headers=auth(tokens["analyst"])).json()["items"][0]["product_id"] == pid
    assert gw.get("/v1/orders/stats", headers=auth(tokens["analyst"])).json()["by_status"].get("paid", 0) >= 1
    fill = gw.get("/v1/warehouses", headers=auth(tokens["logistics"])).json()
    assert {w["status"] for w in fill} <= {"normal", "saturation"} and len(fill) == 4

    # 5. restore the price
    gw.post("/v1/graphql", json={"query": m, "variables": {"id": pid, "p": price}}, headers=auth(tokens["catalog"]))
