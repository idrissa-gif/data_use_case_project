from app.security.jwt import issue_token

from .conftest import gql

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
WEBP = b"RIFF\x00\x00\x00\x00WEBP" + b"\x00" * 64


def up(client, pid="P001", data=PNG, role="catalog_manager", name="x.png"):
    headers = {"Authorization": f"Bearer {issue_token('t', role)}"} if role else {}
    return client.post(f"/v1/products/{pid}/image", files={"file": (name, data, "application/octet-stream")}, headers=headers)


def test_upload_stores_the_file_and_exposes_the_url(client, store):
    r = up(client)
    assert r.status_code == 200
    url = r.json()["image_url"]
    assert url.startswith("/media/P001-") and url.endswith(".png")
    assert list(store.files) == [url.removeprefix("/media/")] and store.files[list(store.files)[0]][1] == "image/png"
    q = gql(client, '{ product(productId: "P001") { imageUrl } product2: product(productId: "P002") { imageUrl } }')
    assert q.json()["data"] == {"product": {"imageUrl": url}, "product2": {"imageUrl": None}}


def test_replacing_a_picture_removes_the_old_file(client, store):
    first = up(client, data=PNG).json()["image_url"]
    second = up(client, data=JPG, name="x.jpg").json()["image_url"]
    assert first != second and list(store.files) == [second.removeprefix("/media/")]


def test_type_comes_from_the_bytes_not_the_name(client, store):
    assert up(client, data=b"<svg onload=alert(1)/>", name="evil.png").json()["error"]["code"] == "invalid_image"
    assert up(client, data=b"GIF89a....", name="a.jpg").status_code == 400
    assert up(client, data=WEBP, name="a.webp").status_code == 200 and not up(client, data=b"").status_code == 200
    assert len(store.files) == 1


def test_size_limit(client, store):
    r = up(client, data=PNG + b"0" * 1_000_000)
    assert r.status_code == 400 and r.json()["error"]["code"] == "image_too_large" and not store.files


def test_only_catalog_managers_upload(client, store):
    assert up(client, role=None).status_code == 401
    assert up(client, role="analyst").status_code == 403
    assert up(client, role="logistics").status_code == 403
    assert up(client, role="admin").status_code == 200 and up(client, role="catalog_manager", pid="P002").status_code == 200


def test_unknown_product(client, store):
    assert up(client, pid="P999").status_code == 404 and not store.files


def test_delete_picture(client, store):
    up(client)
    headers = {"Authorization": f"Bearer {issue_token('t', 'catalog_manager')}"}
    r = client.delete("/v1/products/P001/image", headers=headers)
    assert r.status_code == 200 and r.json()["image_url"] is None and not store.files


def test_store_client_sends_basic_auth_and_maps_failures():
    import base64

    import httpx
    import pytest

    from app.exceptions.errors import UpstreamUnavailable
    from app.storage.images import ImageStore

    seen = []

    def handler(request):
        seen.append((request.method, request.url.path, request.headers.get("authorization"), request.headers.get("content-type")))
        return httpx.Response(201 if request.method == "PUT" else 204)

    store = ImageStore(transport=httpx.MockTransport(handler))
    store.put("P001-0123456789.png", b"\x89PNG", "image/png")
    store.delete("P001-0123456789.png")
    assert seen[0][:2] == ("PUT", "/P001-0123456789.png") and seen[0][3] == "image/png"
    assert seen[0][2] == "Basic " + base64.b64encode(b":").decode()      # empty credentials in tests
    assert seen[1][:2] == ("DELETE", "/P001-0123456789.png")

    broken = ImageStore(transport=httpx.MockTransport(lambda r: httpx.Response(401)))
    with pytest.raises(UpstreamUnavailable):
        broken.put("P001-0123456789.png", b"x", "image/png")
    broken.delete("P001-0123456789.png")    # never raises


def test_upload_is_retried_once_after_a_tunnel_hiccup():
    import httpx
    import pytest

    from app.exceptions.errors import UpstreamUnavailable
    from app.storage.images import ImageStore

    calls = []

    def flaky(request):
        calls.append(1)
        if len(calls) == 1:
            raise httpx.ReadTimeout("stale connection")
        return httpx.Response(201)

    ImageStore(transport=httpx.MockTransport(flaky)).put("P001-0123456789.png", b"x", "image/png")
    assert len(calls) == 2

    calls.clear()
    with pytest.raises(UpstreamUnavailable):      # a refused password is not retried
        ImageStore(transport=httpx.MockTransport(lambda r: calls.append(1) or httpx.Response(401))).put(
            "P001-0123456789.png", b"x", "image/png")
    assert len(calls) == 1
