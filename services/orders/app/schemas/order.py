from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Status = Literal["pending", "paid", "preparing", "payment_failed", "delivered", "cancelled"]


class OrderLineIn(BaseModel):
    product_id: str = Field(min_length=1, max_length=32)
    quantity: int = Field(gt=0, le=1000)


class OrderCreate(BaseModel):
    customer_id: int = Field(gt=0)
    items: list[OrderLineIn] = Field(min_length=1, max_length=100)


class ShopOrderCreate(BaseModel):
    """What a signed-in customer sends: the customer is the token's owner, never a field of the request."""
    items: list[OrderLineIn] = Field(min_length=1, max_length=50)


class OrderLineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    line_no: int
    product_id: str
    quantity: int
    unit_cents: int


class OrderSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    customer_id: int
    status: Status
    total_cents: int
    created_at: datetime | None = None


class OrderOut(OrderSummary):
    items: list[OrderLineOut]


class CustomerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    full_name: str


class WindowStat(BaseModel):
    window_start: datetime
    window_end: datetime
    orders_count: int
    revenue_cents: int
    failed_payments: int


class OrderStats(BaseModel):
    by_status: dict[str, int]
    hours: int
    orders_recent: int
    revenue_recent_cents: int
    windows: list[WindowStat]
