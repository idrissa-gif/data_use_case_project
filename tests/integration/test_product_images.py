"""Product pictures through the gateway. Permissions and validation need no image store; the upload itself does."""
from conftest import auth

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def test_upload_requires_a_token(gw):
    assert gw.post("/v1/products/P001/image", files={"file": ("a.png", PNG)}).status_code == 401


def test_only_catalog_managers_can_upload(gw, tokens):
    for role in ("analyst", "logistics"):
        r = gw.post("/v1/products/P001/image", files={"file": ("a.png", PNG)}, headers=auth(tokens[role]))
        assert r.status_code == 403, role


def test_content_is_checked_not_the_file_name(gw, tokens):
    r = gw.post("/v1/products/P001/image", files={"file": ("a.png", b"<svg onload=alert(1)/>")}, headers=auth(tokens["catalog"]))
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_image"


def test_unknown_product(gw, tokens):
    r = gw.post("/v1/products/P999/image", files={"file": ("a.png", PNG)}, headers=auth(tokens["catalog"]))
    assert r.status_code == 404


def test_products_expose_image_url(gw, tokens):
    r = gw.post("/v1/graphql", headers=auth(tokens["analyst"]),
                json={"query": '{ products(limit: 1) { items { productId imageUrl } } }'})
    item = r.json()["data"]["products"]["items"][0]
    assert item["imageUrl"] is None or item["imageUrl"].startswith("/media/")
