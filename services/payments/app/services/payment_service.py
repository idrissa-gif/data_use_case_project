"""Payment authorisation (simulated PSP).

Idempotent per order: charging an order that is already paid returns the existing payment instead
of charging twice, so the orders service can safely retry after a timeout.
"""
from prometheus_client import Counter

from app.core.config import get_settings
from app.exceptions.errors import NotFound
from app.models.payment import Payment

PAYMENTS = Counter("payments_total", "Payment attempts by outcome", ["status", "reason"])


class PaymentService:
    def __init__(self, repo, publisher):
        self.repo = repo
        self.publisher = publisher

    def charge(self, order_id: str, amount_cents: int) -> tuple[Payment, bool]:
        """Returns (payment, created). created=False means an idempotent replay."""
        existing = self.repo.find_paid(order_id)
        if existing:
            return existing, False
        if amount_cents > get_settings().max_amount_cents:
            status, reason = "failed", "amount_over_limit"
        else:
            status, reason = "paid", None
        payment = self.repo.add(Payment(order_id=order_id, amount_cents=amount_cents, status=status, reason=reason))
        if payment is None:  # lost a race with a concurrent identical request
            return self.repo.find_paid(order_id), False
        PAYMENTS.labels(status, reason or "").inc()
        self.publisher.publish("payments", order_id, {"order_id": order_id, "amount_cents": amount_cents,
                                                      "status": status, "reason": reason})
        return payment, True

    def get(self, payment_id: int) -> Payment:
        p = self.repo.get(payment_id)
        if not p:
            raise NotFound("payment not found")
        return p
