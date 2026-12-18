"""Where orders are kept: the interface the database implements."""

from typing import Protocol

from shop.orders.order import Order


class OrderStore(Protocol):
    def add(self, order: Order) -> None: ...

    def get(self, order_id: str) -> Order | None: ...

    def placed_in(self, year: int, month: int) -> list[Order]: ...
