from .conftest import gql

CREATE = """mutation($i: ProductInput!) { createProduct(input: $i) { productId name priceCents attributes } }"""


def test_query_requires_a_token(client):
    assert gql(client, "{ categories }", role=None).status_code == 401


def test_search_products(client):
    r = gql(client, '{ products(category: "kitchen") { total items { productId name priceCents attributes } } }')
    data = r.json()["data"]["products"]
    assert data["total"] == 1 and data["items"][0]["attributes"]["capacity_ml"] == 350


def test_price_filter_and_lookup(client):
    r = gql(client, "{ products(minPrice: 1000) { items { productId } } product(productId: \"P001\") { name } "
                    "productsByIds(ids: [\"P001\", \"P999\"]) { productId } categories }")
    d = r.json()["data"]
    assert [p["productId"] for p in d["products"]["items"]] == ["P002"]
    assert d["product"]["name"] == "Red Mug"
    assert [p["productId"] for p in d["productsByIds"]] == ["P001"]
    assert d["categories"] == ["garden", "kitchen"]


def test_mutations_need_catalog_manager(client):
    v = {"i": {"productId": "P010", "name": "Kite", "category": "toys", "priceCents": 999, "attributes": {"min_age_years": 6}}}
    r = gql(client, CREATE, role="analyst", variables=v)
    assert r.json()["data"] is None and "forbidden" in r.json()["errors"][0]["message"]
    r = gql(client, CREATE, role="catalog_manager", variables=v)
    assert r.json()["data"]["createProduct"]["attributes"] == {"min_age_years": 6}


def test_validation_errors_carry_a_code(client):
    v = {"i": {"productId": "BAD", "name": "x", "category": "toys", "priceCents": 1}}
    err = gql(client, CREATE, role="admin", variables=v).json()["errors"][0]
    assert err["extensions"]["code"] == "invalid_product_id"
    v = {"i": {"productId": "P001", "name": "dup", "category": "toys", "priceCents": 1}}
    assert gql(client, CREATE, role="admin", variables=v).json()["errors"][0]["extensions"]["code"] == "product_exists"


def test_update_and_delete(client):
    r = gql(client, 'mutation { updateProduct(productId: "P001", input: {priceCents: 500}) { priceCents } }', role="admin")
    assert r.json()["data"]["updateProduct"]["priceCents"] == 500
    r = gql(client, 'mutation { updateProduct(productId: "P001", input: {category: "cars"}) { priceCents } }', role="admin")
    assert r.json()["errors"][0]["extensions"]["code"] == "invalid_category"
    assert gql(client, 'mutation { deleteProduct(productId: "P002") }', role="admin").json()["data"]["deleteProduct"]
    assert gql(client, 'mutation { deleteProduct(productId: "P002") }', role="admin").json()["errors"][0]["extensions"]["code"] == "not_found"


def test_contract_file_matches_the_implementation():
    from pathlib import Path

    from app.schemas.graphql import schema
    contract = Path(__file__).parents[1] / "contracts" / "schema.graphql"
    body = "\n".join(line for line in contract.read_text().splitlines() if not line.startswith("#")).strip()
    assert body == schema.as_str().strip(), "contracts/schema.graphql is out of date"


def test_alias_flooding_is_refused(client):
    query = "{ " + " ".join(f"a{i}: products(limit: 200) {{ total }}" for i in range(20)) + " }"
    r = gql(client, query)
    assert r.json().get("data") is None and r.json()["errors"]
