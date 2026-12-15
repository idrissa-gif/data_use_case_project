import pytest

from app.nlu.router import parse


@pytest.mark.parametrize("text,mode,name", [
    ("stock de P012", "staff", "stock"),
    ("est-ce que P012 est en rupture ?", "customer", "availability"),
    ("détail de P012", "customer", "product"),
    ("quelles sont les alertes ?", "staff", "alerts"),
    ("quelles sont les alertes ?", "customer", "staff_only"),
    ("remplissage des entrepôts", "customer", "staff_only"),
    ("chiffre d'affaires du jour", "staff", "orders_stats"),
    ("une tasse rouge à moins de 10 euros", "customer", "search"),
    ("bonjour", "customer", "greeting"),
    ("quelles catégories avez-vous ?", "customer", "categories"),
])
def test_intents(text, mode, name):
    assert parse(text, mode).name == name


def test_customer_order_needs_both_numbers():
    i = parse("où est ma commande ORD-538056 ? mon numéro client est 17198", "customer")
    assert i.name == "order_status" and i.params == {"order_id": "ORD-538056", "customer_id": 17198}
    assert parse("où est ma commande ORD-538056", "customer").params["customer_id"] is None


def test_staff_order_lookup_needs_no_customer_id():
    assert parse("détail commande ord-77", "staff").params == {"order_id": "ORD-77"}


def test_price_filter_in_cents():
    assert parse("mug à moins de 9,50 euros", "customer").params["max_cents"] == 950


def test_french_words_are_mapped_to_catalogue_english():
    from app.nlu.router import parse

    intent = parse("Une tasse à moins de 10 euros", "shop")
    assert intent.name == "search"
    assert intent.params["keywords"] == ["mug"]
    assert intent.params["max_cents"] == 1000


def test_order_ids_from_the_platform_contain_letters():
    from app.nlu.router import parse

    intent = parse("Où en est la commande ORD-8bdd6ee915e1, client 1000001 ?", "customer")
    assert intent.name == "order_status"
    assert intent.params == {"order_id": "ORD-8BDD6EE915E1", "customer_id": 1000001}
    old = parse("Commande ORD-538056, client 17198", "customer")
    assert old.params == {"order_id": "ORD-538056", "customer_id": 17198}
