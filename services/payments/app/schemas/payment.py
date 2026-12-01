from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ChargeRequest(BaseModel):
    order_id: str = Field(min_length=1, max_length=64)
    amount_cents: int = Field(gt=0, description="Amount in cents (prices are always integers)")


class PaymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    order_id: str
    amount_cents: int
    status: Literal["paid", "failed", "refunded"]
    reason: str | None = None
    created_at: datetime | None = None
