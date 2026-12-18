"""Take the payment for the priced order."""

from dataclasses import dataclass

from shop.orders.checkout.tax import Priced
from shop.orders.gateway import PaymentGateway


@dataclass(frozen=True)
class Paid:
    priced: Priced
    charge: str  # the payment provider's id for the charge


def pay(priced: Priced, card: str, gateway: PaymentGateway) -> Paid:
    return Paid(priced, gateway.charge(priced.total, card))
