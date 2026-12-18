"""What the customer gets back once they have paid."""

from shop.orders.checkout.cart import Cart
from shop.orders.checkout.payment import Paid


def dollars(cents: int) -> str:
    return f"${cents / 100:,.2f}"


def receipt(paid: Paid, cart: Cart) -> list[str]:
    # Quick fix: the paid order has no product names, so
    # take them from the cart. It may have changed since.
    items = []
    for line in cart.lines():
        cost = dollars(line.price * line.quantity)
        items.append(f"{line.quantity} x {line.name}  {cost}")
    p = paid.priced
    return [
        *items,
        f"Discount  -{dollars(p.discount)}",
        f"Shipping  {dollars(p.shipping)}",
        f"Tax  {dollars(p.tax)}",
        f"Total  {dollars(p.total)}",
    ]
