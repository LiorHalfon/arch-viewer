"""A month's sales: orders, revenue, and how many visitors bought something."""

from dataclasses import dataclass

from shop.orders.order import Order


@dataclass(frozen=True)
class MonthlyReport:
    year: int
    month: int
    orders: int
    revenue: int  # cents
    visitors: int

    @property
    def conversion(self) -> float:
        """The share of visitors who placed an order."""
        return self.orders / self.visitors if self.visitors else 0.0


def monthly_report(orders: list[Order], visitors: int, year: int, month: int) -> MonthlyReport:
    return MonthlyReport(year, month, len(orders), sum(o.total for o in orders), visitors)
