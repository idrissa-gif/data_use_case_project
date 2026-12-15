"""Chatbot through the gateway. Skipped when the chatbot container is not part of the running stack.

Answers do not depend on the model being loaded (template fallback), so these tests need no model download.
"""
import pytest
from conftest import auth


@pytest.fixture(scope="module")
def chat_up(gw):
    if gw.get("/v1/health/chatbot").status_code != 200:
        pytest.skip("chatbot service is not running (make up-core starts it)")


def test_staff_chat_requires_a_token(gw, chat_up):
    assert gw.post("/v1/chat", json={"message": "bonjour"}).status_code == 401


def test_shop_chat_is_public_and_finds_products(gw, chat_up):
    r = gw.post("/v1/chat/shop", json={"message": "je cherche une bougie"})
    assert r.status_code == 200
    body = r.json()
    assert body["intent"] == "search" and body["answer"] and body["source"] in {"llm", "template"}


def test_shop_chat_hides_staff_data(gw, chat_up):
    body = gw.post("/v1/chat/shop", json={"message": "quelles sont les alertes de stock ?"}).json()
    assert body["intent"] == "staff_only" and body["data"] == {}


def test_shop_chat_does_not_leak_orders(gw, chat_up, tokens):
    order = gw.get("/v1/orders?limit=1", headers=auth(tokens["analyst"])).json()[0]
    wrong = gw.post("/v1/chat/shop", json={"message": f"commande {order['id']} client {order['customer_id'] + 1}"}).json()
    assert wrong["data"]["found"] is False
    right = gw.post("/v1/chat/shop", json={"message": f"commande {order['id']} client {order['customer_id']}"}).json()
    assert right["data"]["found"] is True and "customer_id" not in right["data"]


def test_staff_chat_applies_the_callers_role(gw, chat_up, tokens):
    ok = gw.post("/v1/chat", json={"message": "chiffre d'affaires"}, headers=auth(tokens["analyst"])).json()
    assert ok["intent"] == "orders_stats" and "commande" in ok["answer"]
    denied = gw.post("/v1/chat", json={"message": "chiffre d'affaires"}, headers=auth(tokens["catalog"])).json()
    assert "n'a pas accès" in denied["answer"]
