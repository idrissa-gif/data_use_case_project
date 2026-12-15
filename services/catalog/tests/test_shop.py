def test_storefront_lists_products_without_a_token(client):
    r = client.get("/v1/shop/products")
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 2
    assert set(body["items"][0]) == {"product_id", "name", "category", "price_cents", "image_url"}


def test_storefront_filters_by_category_search_and_price(client):
    assert [p["product_id"] for p in client.get("/v1/shop/products?category=garden").json()["items"]] == ["P002"]
    assert [p["product_id"] for p in client.get("/v1/shop/products?q=mug").json()["items"]] == ["P001"]
    assert [p["product_id"] for p in client.get("/v1/shop/products?max_price=500").json()["items"]] == ["P001"]


def test_storefront_has_no_write_path_and_limits_page_size(client):
    assert client.post("/v1/shop/products", json={}).status_code in (404, 405)
    assert client.get("/v1/shop/products?limit=500").status_code == 422
    assert client.get("/v1/shop/categories").json() == {"categories": ["garden", "kitchen"]}
