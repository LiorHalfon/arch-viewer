"""How the shop takes money: the interface a payment provider implements."""

from typing import Protocol


class PaymentDeclined(Exception):
    """The card was refused."""


class PaymentGateway(Protocol):
    def charge(self, amount: int, card: str) -> str:
        """Charge `amount` cents to `card` and return the charge's id."""
        ...
