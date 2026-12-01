"""Stock reservation used by the order Saga: reserve -> (payment) -> commit, or release as compensation.

Concurrency: product rows are locked with SELECT ... FOR UPDATE, always in product_id order so two
orders sharing products cannot deadlock. The CHECK (reserved <= quantity) constraint is the last guard.
All operations are idempotent per order_id, so the orders service may retry them safely.
"""
from collections import defaultdict

from prometheus_client import Counter

from app.exceptions.errors import BadRequest, Conflict, NotFound, Unprocessable
from app.models.inventory import Reservation

RESERVATIONS = Counter("stock_reservations_total", "Reservation attempts by outcome", ["result"])


class InventoryService:
    def __init__(self, repo, publisher):
        self.repo = repo
        self.publisher = publisher

    def reserve(self, order_id: str, items: list[tuple[str, int]]) -> list[Reservation]:
        existing = self.repo.reservations(order_id)
        if existing:
            if any(r.status == "released" for r in existing):
                raise Conflict("reservation was already released for this order", code="reservation_released")
            RESERVATIONS.labels("replay").inc()
            return existing

        wanted: dict[str, int] = defaultdict(int)
        for product_id, qty in items:
            wanted[product_id] += qty

        shortages, unknown, created = [], [], []
        for product_id in sorted(wanted):
            qty = wanted[product_id]
            rows = self.repo.lock_product(product_id)
            if not rows:
                unknown.append(product_id)
                continue
            line = next((s for s in rows if s.available >= qty), None)
            if line is None:
                shortages.append({"product_id": product_id, "requested": qty,
                                  "available": max(s.available for s in rows)})
                continue
            line.reserved += qty
            created.append(Reservation(order_id=order_id, product_id=product_id, warehouse_id=line.warehouse_id,
                                       quantity=qty, status="reserved"))

        if unknown or shortages:
            self.repo.rollback()  # all-or-nothing: nothing is held for a partially available order
            RESERVATIONS.labels("rejected").inc()
            if unknown:
                raise Unprocessable("unknown product in inventory", code="unknown_product", details={"products": unknown})
            raise Conflict("insufficient stock", code="insufficient_stock", details={"items": shortages})

        for r in created:
            self.repo.add_reservation(r)
        self.repo.commit()
        RESERVATIONS.labels("reserved").inc()
        return created

    def release(self, order_id: str) -> list[Reservation]:
        """Saga compensation: give the reserved units back."""
        rows = self._locked_reservations(order_id)
        for r in rows:
            if r.status == "reserved":
                stock = self.repo.get(r.product_id, r.warehouse_id, lock=True)
                stock.reserved -= r.quantity
                r.status = "released"
            elif r.status == "committed":
                self.repo.rollback()
                raise Conflict("order already committed, cannot release", code="reservation_committed")
        self.repo.commit()
        RESERVATIONS.labels("released").inc()
        return rows

    def commit(self, order_id: str) -> list[Reservation]:
        """Payment succeeded: the reserved units leave the stock for good."""
        rows = self._locked_reservations(order_id)
        sold = []
        for r in rows:
            if r.status == "released":
                self.repo.rollback()
                raise Conflict("reservation was released, cannot commit", code="reservation_released")
            if r.status == "reserved":
                stock = self.repo.get(r.product_id, r.warehouse_id, lock=True)
                stock.quantity -= r.quantity
                stock.reserved -= r.quantity
                r.status = "committed"
                sold.append(r)
        self.repo.commit()
        for r in sold:  # feeds the stock-out projection job (Spark)
            self.publisher.publish("stock", str(r.warehouse_id), {"warehouse_id": r.warehouse_id,
                                                                  "product_id": r.product_id, "delta": -r.quantity})
        RESERVATIONS.labels("committed").inc()
        return rows

    def adjust(self, product_id: str, warehouse_id: int, delta: int):
        """Manual correction or delivery (logistics): quantity += delta."""
        if delta == 0:
            raise BadRequest("delta must not be 0")
        stock = self.repo.get(product_id, warehouse_id, lock=True)
        if not stock:
            raise NotFound("no stock line for this product and warehouse")
        if stock.quantity + delta < stock.reserved:
            self.repo.rollback()
            raise Conflict("quantity would drop below reserved units", code="below_reserved",
                           details={"quantity": stock.quantity, "reserved": stock.reserved})
        stock.quantity += delta
        self.repo.commit()
        self.publisher.publish("stock", str(warehouse_id), {"warehouse_id": warehouse_id, "product_id": product_id,
                                                            "delta": delta})
        return stock

    def _locked_reservations(self, order_id: str) -> list[Reservation]:
        rows = self.repo.reservations(order_id, lock=True)
        if not rows:
            raise NotFound("no reservation for this order")
        return rows
