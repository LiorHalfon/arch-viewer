"""What delivery costs: free from $50, once the discounts are taken off."""

from shop.orders.checkout import discounts
from shop.orders.checkout.cart import Cart

FLAT = 499
FREE_OVER = 5000


def base_cost(cart: Cart) -> int:
    return FLAT if cart.items else 0


def cost(cart: Cart, coupon: str | None) -> int:
    if cart.subtotal() - discounts.discount(cart, coupon) >= FREE_OVER:
        return 0
    return base_cost(cart)
