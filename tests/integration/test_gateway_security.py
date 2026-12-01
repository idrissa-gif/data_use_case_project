"""Gateway + RBAC: 401 at the gateway without a valid token, 403 from the service for a wrong role."""
from conftest import auth


def test_health_routes_are_public(gw):
    for s in ("auth", "orders", "inventory", "payments", "catalog"):
        r = gw.get(f"/v1/health/{s}")
        assert r.status_code == 200 and r.json()["service"] == s


def test_login_rejects_bad_credentials(gw):
    assert gw.post("/v1/auth/login", json={"username": "admin", "password": "wrong"}).status_code == 401


def test_gateway_requires_a_token(gw):
    for path in ("/v1/orders", "/v1/inventory", "/v1/payments", "/v1/alerts", "/v1/admin/users"):
        r = gw.get(path)
        assert r.status_code == 401, path
    assert gw.post("/v1/graphql", json={"query": "{ categories }"}).status_code == 401


def test_gateway_rejects_a_forged_token(gw):
    forged = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ4Iiwicm9sZSI6ImFkbWluIiwiaXNzIjoibWFya2V0LWF1dGgiLCJleHAiOjk5OTk5OTk5OTl9.bad"
    assert gw.get("/v1/orders", headers=auth(forged)).status_code == 401


def test_services_enforce_roles(gw, tokens):
    assert gw.get("/v1/admin/users", headers=auth(tokens["analyst"])).status_code == 403
    assert gw.get("/v1/payments", headers=auth(tokens["logistics"])).status_code == 403
    assert gw.patch("/v1/inventory/P001/1", json={"delta": 1}, headers=auth(tokens["analyst"])).status_code == 403
    r = gw.post("/v1/graphql", headers=auth(tokens["analyst"]),
                json={"query": 'mutation { deleteProduct(productId: "P001") }'})
    assert "forbidden" in r.json()["errors"][0]["message"]


def test_request_id_is_propagated(gw, tokens):
    r = gw.get("/v1/orders?limit=1", headers=auth(tokens["analyst"], **{"X-Request-ID": "trace-me-123"}))
    assert r.headers["x-request-id"] == "trace-me-123"


def test_errors_share_one_format(gw, tokens):
    body = gw.get("/v1/orders/ORD-DOES-NOT-EXIST", headers=auth(tokens["analyst"])).json()
    assert body["error"]["code"] == "not_found" and "request_id" in body["error"]
