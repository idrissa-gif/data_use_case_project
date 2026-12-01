from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.payment import Payment


class PaymentRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, payment_id: int) -> Payment | None:
        return self.db.get(Payment, payment_id)

    def find_paid(self, order_id: str) -> Payment | None:
        return self.db.scalar(select(Payment).where(Payment.order_id == order_id, Payment.status == "paid"))

    def add(self, payment: Payment) -> Payment | None:
        """Insert; returns None when the unique 'one paid payment per order' index rejects it (concurrent retry)."""
        self.db.add(payment)
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            return None
        self.db.refresh(payment)
        return payment

    def search(self, order_id: str | None, status: str | None, limit: int, offset: int) -> list[Payment]:
        q = select(Payment).order_by(Payment.created_at.desc(), Payment.id.desc()).limit(limit).offset(offset)
        if order_id:
            q = q.where(Payment.order_id == order_id)
        if status:
            q = q.where(Payment.status == status)
        return list(self.db.scalars(q))
