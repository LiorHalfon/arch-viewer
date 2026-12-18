"""Tax, and the order's price in full."""

from dataclasses import dataclass

from shop.orders.checkout import discounts, shipping
from shop.orders.checkout.cart import Cart

RATE_PERCENT = 8


@dataclass(frozen=True)
class Priced:
    subtotal: int
    discount: int
    shipping: int
    tax: int
    total: int


def price(cart: Cart, coupon: str | None) -> Priced:
    subtotal = cart.subtotal()
    off = discounts.discount(cart, coupon)
    delivery = shipping.cost(cart, coupon)
    tax = round((subtotal - off + delivery) * RATE_PERCENT / 100)
    return Priced(subtotal, off, delivery, tax, subtotal - off + delivery + tax)
