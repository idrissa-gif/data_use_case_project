from datetime import datetime

from sqlalchemy import DateTime, ForeignKeyConstraint, Integer, Text, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Warehouse(Base):
    __tablename__ = "warehouses"
    __table_args__ = {"schema": "inventory"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    city: Mapped[str] = mapped_column(Text)
    capacity_units: Mapped[int] = mapped_column(Integer)


class Stock(Base):
    """inventory.stock — product_id refers to the MongoDB catalog (checked in code, no cross-store FK)."""
    __tablename__ = "stock"
    __table_args__ = {"schema": "inventory"}

    product_id: Mapped[str] = mapped_column(Text, primary_key=True)
    warehouse_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    quantity: Mapped[int] = mapped_column(Integer)
    reserved: Mapped[int] = mapped_column(Integer, default=0)
    reorder_level: Mapped[int] = mapped_column(Integer, default=20)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    @property
    def available(self) -> int:
        return self.quantity - self.reserved


class Reservation(Base):
    """One row per (order, product): makes reserve/release idempotent and the Saga compensation exact."""
    __tablename__ = "reservations"
    __table_args__ = (
        ForeignKeyConstraint(["product_id", "warehouse_id"], ["inventory.stock.product_id", "inventory.stock.warehouse_id"]),
        {"schema": "inventory"},
    )

    order_id: Mapped[str] = mapped_column(Text, primary_key=True)
    product_id: Mapped[str] = mapped_column(Text, primary_key=True)
    warehouse_id: Mapped[int] = mapped_column(Integer)
    quantity: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(Text, default="reserved")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
