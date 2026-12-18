"""Orders kept in SQLite, through SQLAlchemy."""

from dataclasses import asdict
from datetime import datetime

from sqlalchemy import JSON, Column, DateTime, Integer, MetaData, Row, String, Table, create_engine

from shop.orders.order import Line, Order
from shop.orders.store import OrderStore

metadata = MetaData()
orders = Table(
    "orders",
    metadata,
    Column("id", String, primary_key=True),
    Column("placed", DateTime, nullable=False),
    Column("lines", JSON, nullable=False),
    Column("total", Integer, nullable=False),
    Column("charge", String, nullable=False),
)


class SqliteStore(OrderStore):
    def __init__(self, url: str) -> None:
        self.engine = create_engine(url)
        metadata.create_all(self.engine)

    def add(self, order: Order) -> None:
        row = {**asdict(order), "lines": [asdict(line) for line in order.lines]}
        with self.engine.begin() as db:
            db.execute(orders.insert().values(**row))

    def get(self, order_id: str) -> Order | None:
        with self.engine.begin() as db:
            row = db.execute(orders.select().where(orders.c.id == order_id)).first()
        return _order(row) if row else None

    def placed_in(self, year: int, month: int) -> list[Order]:
        start, end = datetime(year, month, 1), datetime(year + month // 12, month % 12 + 1, 1)
        query = orders.select().where(orders.c.placed >= start, orders.c.placed < end)
        with self.engine.begin() as db:
            return [_order(row) for row in db.execute(query.order_by(orders.c.placed))]


def _order(row: Row) -> Order:
    lines = tuple(Line(**line) for line in row.lines)
    return Order(row.id, row.placed, lines, row.total, row.charge)
