"""An order as the shop keeps it, once it is paid."""

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Line:
    sku: str
    name: str
    price: int  # cents, for one
    quantity: int


@dataclass(frozen=True)
class Order:
    id: str
    placed: datetime
    lines: tuple[Line, ...]
    total: int  # cents
    charge: str  # the payment provider's id for the charge
