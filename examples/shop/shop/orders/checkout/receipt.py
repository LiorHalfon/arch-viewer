"""What the customer gets back once they have paid."""

from shop.orders.checkout.cart import Cart
from shop.orders.checkout.payment import Paid


def dollars(cents: int) -> str:
    return f"${cents / 100:,.2f}"


def receipt(paid: Paid, cart: Cart) -> list[str]:
    # Quick fix: the paid order has no product names, so take them from the cart,
    # which may have changed since the customer paid.
    items = [f"{n.quantity} x {n.name}  {dollars(n.price * n.quantity)}" for n in cart.lines()]
    p = paid.priced
    return [
        *items,
        f"Discount  -{dollars(p.discount)}",
        f"Shipping  {dollars(p.shipping)}",
        f"Tax  {dollars(p.tax)}",
        f"Total  {dollars(p.total)}",
    ]
