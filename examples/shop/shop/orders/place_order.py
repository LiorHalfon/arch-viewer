"""Place an order: price the cart, take the payment, keep the order."""

from datetime import datetime
from uuid import uuid4

from shop.orders.checkout.cart import Cart
from shop.orders.checkout.payment import pay
from shop.orders.checkout.receipt import receipt
from shop.orders.checkout.tax import price
from shop.orders.gateway import PaymentGateway
from shop.orders.order import Order
from shop.orders.store import OrderStore


def place_order(
    cart: Cart,
    coupon: str | None,
    card: str,
    store: OrderStore,
    gateway: PaymentGateway,
    placed: datetime,
) -> tuple[Order, list[str]]:
    paid = pay(price(cart, coupon), card, gateway)
    order = Order(uuid4().hex, placed, tuple(cart.lines()), paid.priced.total, paid.charge)
    store.add(order)
    return order, receipt(paid, cart)
