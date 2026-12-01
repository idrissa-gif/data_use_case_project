"""Access to the `inventory` schema. Methods do not commit: the service owns the transaction."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.inventory import Reservation, Stock


class StockRepository:
    def __init__(self, db: Session):
        self.db = db

    def search(self, product_id: str | None, warehouse_id: int | None, low_only: bool, limit: int, offset: int) -> list[Stock]:
        q = select(Stock).order_by(Stock.product_id, Stock.warehouse_id).limit(limit).offset(offset)
        if product_id:
            q = q.where(Stock.product_id == product_id)
        if warehouse_id:
            q = q.where(Stock.warehouse_id == warehouse_id)
        if low_only:
            q = q.where(Stock.quantity - Stock.reserved <= Stock.reorder_level)
        return list(self.db.scalars(q))

    def get(self, product_id: str, warehouse_id: int, lock: bool = False) -> Stock | None:
        q = select(Stock).where(Stock.product_id == product_id, Stock.warehouse_id == warehouse_id)
        return self.db.scalar(q.with_for_update() if lock else q)

    def lock_product(self, product_id: str) -> list[Stock]:
        """Row-locks every warehouse line of a product, most available first (SELECT ... FOR UPDATE)."""
        q = (select(Stock).where(Stock.product_id == product_id)
             .order_by((Stock.quantity - Stock.reserved).desc()).with_for_update())
        return list(self.db.scalars(q))

    def reservations(self, order_id: str, lock: bool = False) -> list[Reservation]:
        q = select(Reservation).where(Reservation.order_id == order_id).order_by(Reservation.product_id)
        return list(self.db.scalars(q.with_for_update() if lock else q))

    def add_reservation(self, reservation: Reservation) -> None:
        self.db.add(reservation)

    def commit(self) -> None:
        self.db.commit()

    def rollback(self) -> None:
        self.db.rollback()
