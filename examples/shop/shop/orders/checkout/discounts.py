"""Coupons, and what each one takes off."""

from shop.orders.checkout import shipping
from shop.orders.checkout.cart import Cart

PERCENT_OFF = {"WELCOME10": 10}
FREESHIP = "FREESHIP"  # worth the shipping, when the order does not already ship free


def discount(cart: Cart, coupon: str | None) -> int:
    if coupon == FREESHIP:
        return 0 if cart.subtotal() >= shipping.FREE_OVER else shipping.base_cost(cart)
    return cart.subtotal() * PERCENT_OFF.get(coupon or "", 0) // 100
