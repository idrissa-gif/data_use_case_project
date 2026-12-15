from sqlalchemy import func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.order import Customer, IdempotencyKey, Order, OrderItem


class OrderRepository:
    def __init__(self, db: Session):
        self.db = db

    def customer_exists(self, customer_id: int) -> bool:
        return self.db.get(Customer, customer_id) is not None

    def ensure_customer(self, customer_id: int, email: str, full_name: str) -> None:
        """Create the orders-side row of a shop customer on their first order (idempotent)."""
        self.db.execute(text("INSERT INTO orders.customers (id, email, full_name) VALUES (:i, :e, :n) "
                             "ON CONFLICT DO NOTHING"), {"i": customer_id, "e": email, "n": full_name})
        self.db.commit()

    def list_customers(self, limit: int, offset: int) -> list[Customer]:
        return list(self.db.scalars(select(Customer).order_by(Customer.id).limit(limit).offset(offset)))

    def find_by_idempotency_key(self, key: str) -> Order | None:
        order_id = self.db.scalar(select(IdempotencyKey.order_id).where(IdempotencyKey.key == key))
        return self.get(order_id) if order_id else None

    def create_pending(self, order: Order, items: list[OrderItem], idempotency_key: str) -> bool:
        """Order + lines + idempotency key in one transaction. False if the key was taken concurrently."""
        self.db.add_all([order, *items, IdempotencyKey(key=idempotency_key, order_id=order.id)])
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            return False
        return True

    def set_status(self, order_id: str, status: str) -> None:
        self.db.execute(update(Order).where(Order.id == order_id).values(status=status))
        self.db.commit()

    def get(self, order_id: str) -> Order | None:
        return self.db.scalar(select(Order).where(Order.id == order_id))

    def items(self, order_id: str) -> list[OrderItem]:
        return list(self.db.scalars(select(OrderItem).where(OrderItem.order_id == order_id).order_by(OrderItem.line_no)))

    def search(self, customer_id: int | None, status: str | None, limit: int, offset: int) -> list[Order]:
        q = select(Order).order_by(Order.created_at.desc()).limit(limit).offset(offset)
        if customer_id:
            q = q.where(Order.customer_id == customer_id)
        if status:
            q = q.where(Order.status == status)
        return list(self.db.scalars(q))

    def stats(self, hours: int) -> dict:
        by_status = dict(self.db.execute(select(Order.status, func.count()).group_by(Order.status)).all())
        recent = self.db.execute(
            text("SELECT count(*) AS n, COALESCE(sum(total_cents) FILTER (WHERE status = 'paid'), 0) AS revenue "
                 "FROM orders.orders WHERE created_at >= now() - make_interval(hours => :h)"), {"h": hours}).mappings().one()
        return {"by_status": by_status, "orders_recent": recent["n"], "revenue_recent_cents": int(recent["revenue"])}

    def window_stats(self, minutes: int) -> list[dict]:
        """Per-minute aggregates written by the Spark job orders_window (schema analytics, read-only grant)."""
        rows = self.db.execute(text(
            "SELECT window_start, window_end, orders_count, revenue_cents, failed_payments "
            "FROM analytics.orders_window_stats WHERE window_start >= now() - make_interval(mins => :m) "
            "ORDER BY window_start"), {"m": minutes}).mappings()
        return [dict(r) for r in rows]
