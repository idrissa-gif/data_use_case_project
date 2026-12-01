import httpx
import pytest

from app.clients.downstream import InventoryClient, PaymentsClient
from app.clients.resilience import CircuitBreaker
from app.exceptions.errors import Conflict, UpstreamUnavailable


def transport(responses):
    """MockTransport that replays a list of responses (or exceptions) and records the requests."""
    seen = []

    def handler(request):
        seen.append(request)
        item = responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    return httpx.MockTransport(handler), seen


def test_retries_transient_failures_then_succeeds():
    t, seen = transport([httpx.Response(503), httpx.ConnectError("boom"), httpx.Response(201, json={"status": "paid"})])
    client = PaymentsClient(transport=t, sleep=lambda s: None)
    assert client.charge("O1", 100)["status"] == "paid"
    assert len(seen) == 3
    assert seen[0].headers["authorization"].startswith("Bearer ")


def test_gives_up_after_retries():
    t, seen = transport([httpx.Response(500)] * 3)
    with pytest.raises(UpstreamUnavailable):
        PaymentsClient(transport=t, sleep=lambda s: None).charge("O1", 100)
    assert len(seen) == 3


def test_business_errors_are_not_retried_and_keep_their_code():
    body = {"error": {"code": "insufficient_stock", "message": "insufficient stock", "details": {"items": []}}}
    t, seen = transport([httpx.Response(409, json=body)])
    with pytest.raises(Conflict) as e:
        InventoryClient(transport=t, sleep=lambda s: None).reserve("O1", [{"product_id": "P1", "quantity": 1}])
    assert e.value.code == "insufficient_stock" and len(seen) == 1


def test_circuit_opens_then_half_opens():
    now = [0.0]
    b = CircuitBreaker("x", threshold=2, reset_seconds=10, clock=lambda: now[0])
    b.record_failure()
    assert b.state == "closed"
    b.record_failure()
    assert b.state == "open"
    now[0] = 11
    assert b.state == "half_open"
    b.record_failure()  # trial call failed: open again
    assert b.state == "open"
    now[0] = 30
    b.record_success()
    assert b.state == "closed"


def test_open_circuit_fails_fast_without_calling():
    t, seen = transport([httpx.Response(500)] * 10)
    client = PaymentsClient(transport=t, sleep=lambda s: None)
    client.breaker.threshold = 2
    with pytest.raises(UpstreamUnavailable):
        client.charge("O1", 1)
    calls = len(seen)
    with pytest.raises(UpstreamUnavailable) as e:
        client.charge("O2", 1)
    assert "circuit open" in e.value.message and len(seen) == calls
