from app.security.jwt import decode_token

from .conftest import bearer


def test_login_returns_a_valid_jwt(client):
    r = client.post("/v1/auth/login", json={"username": "alice", "password": "s3cret-pass"})
    assert r.status_code == 200
    body = r.json()
    claims = decode_token(body["access_token"])
    assert claims["sub"] == "alice" and claims["role"] == "analyst" and claims["iss"] == "market-auth"


def test_wrong_password_and_unknown_user_look_the_same(client):
    a = client.post("/v1/auth/login", json={"username": "alice", "password": "nope"})
    b = client.post("/v1/auth/login", json={"username": "ghost", "password": "nope"})
    assert a.status_code == b.status_code == 401
    assert a.json()["error"]["code"] == b.json()["error"]["code"] == "invalid_credentials"


def test_inactive_user_cannot_login(client):
    assert client.post("/v1/auth/login", json={"username": "bob", "password": "s3cret-pass"}).status_code == 401


def test_me_requires_a_token(client):
    assert client.get("/v1/auth/me").status_code == 401
    r = client.get("/v1/auth/me", headers=bearer("logistics", "carol"))
    assert r.json() == {"username": "carol", "role": "logistics"}


def test_tampered_token_is_rejected(client):
    token = bearer("admin")["Authorization"] + "x"
    assert client.get("/v1/auth/me", headers={"Authorization": token}).status_code == 401


def test_admin_endpoints_are_admin_only(client):
    assert client.get("/v1/admin/users").status_code == 401
    assert client.get("/v1/admin/users", headers=bearer("analyst")).status_code == 403
    r = client.get("/v1/admin/users", headers=bearer("admin"))
    assert r.status_code == 200 and {"alice", "bob"} <= {u["username"] for u in r.json()}


def test_admin_creates_and_updates_users(client):
    h = bearer("admin")
    r = client.post("/v1/admin/users", json={"username": "dave", "password": "longpassword", "role": "analyst"}, headers=h)
    assert r.status_code == 201
    uid = r.json()["id"]
    dup = client.post("/v1/admin/users", json={"username": "dave", "password": "longpassword", "role": "analyst"}, headers=h)
    assert dup.status_code == 409
    r = client.patch(f"/v1/admin/users/{uid}", json={"role": "catalog_manager"}, headers=h)
    assert r.json()["role"] == "catalog_manager"
    assert client.post("/v1/auth/login", json={"username": "dave", "password": "longpassword"}).json()["role"] == "catalog_manager"


def test_unknown_role_is_rejected_by_validation(client):
    r = client.post("/v1/admin/users", json={"username": "eve", "password": "longpassword", "role": "root"},
                    headers=bearer("admin"))
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"


def test_disabled_or_demoted_user_loses_access_before_token_expiry(client, repo):
    h = bearer("admin")
    assert client.get("/v1/admin/users", headers=h).status_code == 200
    admin = repo.get_by_username("admin")
    admin.role = "analyst"
    r = client.get("/v1/admin/users", headers=h)
    assert r.status_code == 401 and r.json()["error"]["code"] == "stale_token"
    admin.role, admin.active = "admin", False
    assert client.get("/v1/auth/me", headers=h).json()["error"]["code"] == "account_disabled"


def test_register_creates_a_customer_and_signs_in(client, repo):
    r = client.post("/v1/auth/register", json={"full_name": "Ada Lovelace", "email": "Ada@Example.com", "password": "correct-horse"})
    assert r.status_code == 201
    body = r.json()
    assert body["role"] == "customer" and body["username"] == "ada@example.com" and body["full_name"] == "Ada Lovelace"
    import jwt as pyjwt
    claims = pyjwt.decode(body["access_token"], "test-secret", algorithms=["HS256"], issuer="market-auth")
    assert claims["role"] == "customer" and claims["cid"] >= 1_000_000 and claims["name"] == "Ada Lovelace"
    assert client.post("/v1/auth/login", json={"username": "ada@example.com", "password": "correct-horse"}).status_code == 200


def test_register_cannot_pick_a_role_and_rejects_duplicates_and_weak_input(client):
    ok = {"full_name": "Bob Stone", "email": "bob.s@example.com", "password": "correct-horse"}
    r = client.post("/v1/auth/register", json={**ok, "role": "admin"})
    assert r.status_code == 201 and r.json()["role"] == "customer"
    assert client.post("/v1/auth/register", json=ok).status_code == 409
    assert client.post("/v1/auth/register", json={**ok, "email": "nope"}).status_code == 422
    assert client.post("/v1/auth/register", json={**ok, "email": "x@y.io", "password": "short"}).status_code == 422
