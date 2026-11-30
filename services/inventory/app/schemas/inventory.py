from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class StockOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    product_id: str
    warehouse_id: int
    quantity: int
    reserved: int
    available: int
    reorder_level: int
    updated_at: datetime | None = None


class ReserveItem(BaseModel):
    product_id: str = Field(min_length=1, max_length=32)
    quantity: int = Field(gt=0, le=10000)


class ReserveRequest(BaseModel):
    order_id: str = Field(min_length=1, max_length=64)
    items: list[ReserveItem] = Field(min_length=1, max_length=200)


class ReservationLine(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    product_id: str
    warehouse_id: int
    quantity: int
    status: Literal["reserved", "released", "committed"]


class ReservationOut(BaseModel):
    order_id: str
    items: list[ReservationLine]


class AdjustRequest(BaseModel):
    delta: int = Field(description="Units added (delivery) or removed (correction), never 0")
    reason: str | None = Field(default=None, max_length=200)


class WarehouseFill(BaseModel):
    warehouse_id: int
    name: str
    city: str
    capacity_units: int
    units_stored: int
    fill_rate_pct: Decimal
    status: Literal["normal", "saturation"]


class AlertOut(BaseModel):
    id: int
    kind: str
    severity: str
    subject: str
    detail: dict[str, Any]
    window_start: datetime | None = None
    created_at: datetime


class AlertSummary(BaseModel):
    since_minutes: int
    counts: dict[str, int]


class ProjectionOut(BaseModel):
    product_id: str
    warehouse_id: int
    window_start: datetime
    sales_per_min: Decimal
    stock_left: int
    minutes_to_zero: Decimal | None = None
