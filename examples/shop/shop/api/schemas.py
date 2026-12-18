"""What the API takes in and sends back."""

from datetime import datetime

from pydantic import BaseModel, Field


class LineIn(BaseModel):
    sku: str
    quantity: int = Field(default=1, ge=1)


class OrderIn(BaseModel):
    lines: list[LineIn]
    coupon: str | None = None
    card: str  # the payment provider's token for the card


class OrderOut(BaseModel):
    id: str
    total: int  # cents
    receipt: list[str]


class SavedOrderOut(BaseModel):
    id: str
    placed: datetime
    total: int  # cents
    charge: str


class ProductOut(BaseModel):
    sku: str
    name: str
    price: int  # cents


class ReportOut(BaseModel):
    year: int
    month: int
    orders: int
    revenue: int  # cents
    visitors: int
    conversion: float
