"""What the customer means to buy."""

from dataclasses import dataclass, field

from shop.orders.catalog import find
from shop.orders.order import Line


@dataclass
class Cart:
    items: dict[str, int] = field(default_factory=dict)  # sku -> quantity

    def add(self, sku: str, quantity: int = 1) -> None:
        find(sku)  # only what the shop sells
        self.items[sku] = self.items.get(sku, 0) + quantity

    def lines(self) -> list[Line]:
        return [
            Line(sku, find(sku).name, find(sku).price, quantity)
            for sku, quantity in sorted(self.items.items())
        ]

    def subtotal(self) -> int:
        return sum(line.price * line.quantity for line in self.lines())
