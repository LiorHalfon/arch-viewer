"""Orders kept in memory: for tests, and for trying the API without a database."""

from shop.orders.order import Order
from shop.orders.store import OrderStore


class MemoryStore(OrderStore):
    def __init__(self) -> None:
        self.orders: dict[str, Order] = {}

    def add(self, order: Order) -> None:
        self.orders[order.id] = order

    def get(self, order_id: str) -> Order | None:
        return self.orders.get(order_id)

    def placed_in(self, year: int, month: int) -> list[Order]:
        return [o for o in self.orders.values() if (o.placed.year, o.placed.month) == (year, month)]
