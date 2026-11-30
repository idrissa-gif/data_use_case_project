"""Order placement as an orchestrated Saga.

    1. idempotency: the same Idempotency-Key returns the same order, nothing is redone
    2. price every line from the catalog (the client never sets prices)
    3. persist the order as `pending` together with the key (one transaction)
    4. inventory: reserve all lines (all-or-nothing)       -> 409 insufficient_stock => order cancelled
    5. payments: charge the total                          -> failed => release stock (compensation)
    6. inventory: commit the reservation                   -> order paid
Every downstream call is idempotent per order_id, which makes the client retries in step 4-6 safe.
"""
import logging
import uuid
from dataclasses import dataclass

from prometheus_client import Counter

from app.exceptions.errors import Conflict, NotFound, Unprocessable, UpstreamUnavailable
from app.models.order import Order, OrderItem

log = logging.getLogger(__name__)
ORDERS = Counter("orders_total", "Orders placed by final status", ["status"])
COMPENSATIONS = Counter("saga_compensations_total", "Stock releases triggered by the Saga", ["reason"])


@dataclass
class OrderView:
    order: Order
    items: list[OrderItem]


class OrderService:
    def __init__(self, repo, catalog, inventory, payments, publisher):
        self.repo, self.catalog, self.inventory, self.payments, self.publisher = repo, catalog, inventory, payments, publisher

    def place_order(self, customer_id: int, lines: list[tuple[str, int]], idempotency_key: str,
                    request_id: str | None = None) -> tuple[OrderView, bool]:
        existing = self.repo.find_by_idempotency_key(idempotency_key)
        if existing:
            return self.view(existing), False
        if not self.repo.customer_exists(customer_id):
            raise Unprocessable("unknown customer", code="unknown_customer")

        merged: dict[str, int] = {}
        for product_id, qty in lines:
            merged[product_id] = merged.get(product_id, 0) + qty
        products = self.catalog.products(sorted(merged), request_id)
        missing = sorted(set(merged) - set(products))
        if missing:
            raise Unprocessable("unknown product", code="unknown_product", details={"products": missing})

        order_id = "ORD-" + uuid.uuid4().hex[:12].upper()
        items = [OrderItem(order_id=order_id, line_no=n, product_id=pid, quantity=qty,
                           unit_cents=products[pid]["priceCents"])
                 for n, (pid, qty) in enumerate(merged.items(), start=1)]
        total = sum(i.quantity * i.unit_cents for i in items)
        order = Order(id=order_id, customer_id=customer_id, status="pending", total_cents=total)
        if not self.repo.create_pending(order, items, idempotency_key):
            # A concurrent request with the same key won the race: return its order.
            return self.view(self.repo.find_by_idempotency_key(idempotency_key)), False

        status, warehouses = self._run_saga(order, items, request_id)
        order.status = status
        ORDERS.labels(status).inc()
        if status in ("paid", "payment_failed"):
            self.publisher.publish("orders", order_id, {
                "order_id": order_id, "customer_id": customer_id, "total_cents": total, "status": status,
                "items": [{"product_id": i.product_id, "warehouse_id": warehouses.get(i.product_id),
                           "quantity": i.quantity, "unit_cents": i.unit_cents} for i in items]})
        return OrderView(order, items), True

    def _run_saga(self, order: Order, items: list[OrderItem], rid) -> tuple[str, dict]:
        oid = order.id
        try:
            reserved = self.inventory.reserve(oid, [{"product_id": i.product_id, "quantity": i.quantity} for i in items], rid)
        except (Conflict, Unprocessable, UpstreamUnavailable) as exc:
            self.repo.set_status(oid, "cancelled")
            ORDERS.labels("cancelled").inc()
            exc.details = {**exc.details, "order_id": oid}
            raise
        warehouses = {r["product_id"]: r["warehouse_id"] for r in reserved}

        try:
            payment = self.payments.charge(oid, order.total_cents, rid)
        except UpstreamUnavailable:
            self._compensate(oid, "payments_unavailable", rid)
            self.repo.set_status(oid, "cancelled")
            ORDERS.labels("cancelled").inc()
            raise
        if payment["status"] != "paid":
            self._compensate(oid, payment.get("reason") or "payment_failed", rid)
            self.repo.set_status(oid, "payment_failed")
            return "payment_failed", warehouses

        try:
            self.inventory.commit(oid, rid)
        except UpstreamUnavailable:
            # Money is taken: the order stays paid. The reservation keeps the units held and the
            # commit is idempotent, so it can be replayed later; we log it for follow-up.
            log.error("order %s paid but stock commit failed; reservation kept for replay", oid)
        self.repo.set_status(oid, "paid")
        return "paid", warehouses

    def _compensate(self, order_id: str, reason: str, rid) -> None:
        COMPENSATIONS.labels(reason).inc()
        try:
            self.inventory.release(order_id, rid)
        except Exception:
            log.exception("compensation failed for %s: stock stays reserved until manual release", order_id)

    def view(self, order: Order) -> OrderView:
        return OrderView(order, self.repo.items(order.id))

    def get(self, order_id: str) -> OrderView:
        order = self.repo.get(order_id)
        if not order:
            raise NotFound("order not found")
        return self.view(order)
