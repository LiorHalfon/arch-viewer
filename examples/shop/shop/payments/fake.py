"""A payment provider that takes no money: for tests."""

from shop.orders.gateway import PaymentDeclined, PaymentGateway


class FakeGateway(PaymentGateway):
    DECLINED = "tok_declined"  # the one card it refuses

    def __init__(self) -> None:
        self.charges: list[tuple[str, int]] = []  # (card, amount)

    def charge(self, amount: int, card: str) -> str:
        if card == self.DECLINED:
            raise PaymentDeclined("Your card was declined")
        self.charges.append((card, amount))
        return f"fake-charge-{len(self.charges)}"
