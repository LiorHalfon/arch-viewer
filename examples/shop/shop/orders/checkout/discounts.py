"""Coupons, and what each one takes off."""

from shop.orders.checkout import shipping
from shop.orders.checkout.cart import Cart

PERCENT_OFF = {"WELCOME10": 10}
FREESHIP = "FREESHIP"  # worth whatever the shipping costs


def discount(cart: Cart, coupon: str | None) -> int:
    if coupon == FREESHIP:
        return shipping.base_cost(cart)
    return cart.subtotal() * PERCENT_OFF.get(coupon or "", 0) // 100
