"""Place an order, and look one up."""

from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException

from shop.analytics import events
from shop.api.dependencies import Analytics, Gateway, Store, Visitor
from shop.api.schemas import OrderIn, OrderOut, SavedOrderOut
from shop.orders.checkout.cart import Cart
from shop.orders.gateway import PaymentDeclined
from shop.orders.place_order import place_order

router = APIRouter(prefix="/orders", tags=["orders"])


@router.post("", status_code=201)
def create(
    body: OrderIn, store: Store, gateway: Gateway, analytics: Analytics, visitor: Visitor
) -> OrderOut:
    cart = Cart()
    try:
        for line in body.lines:
            cart.add(line.sku, line.quantity)
        order, receipt = place_order(
            cart, body.coupon, body.card, store, gateway, datetime.now(UTC)
        )
    except LookupError as unknown:
        raise HTTPException(404, str(unknown)) from unknown
    except PaymentDeclined as declined:
        raise HTTPException(402, str(declined)) from declined
    analytics.track(visitor, events.ORDER_PLACED, {"total": order.total})
    return OrderOut(id=order.id, total=order.total, receipt=receipt)


@router.get("/{order_id}")
def read(order_id: str, store: Store) -> SavedOrderOut:
    order = store.get(order_id)
    if order is None:
        raise HTTPException(404, f"No order {order_id}")
    return SavedOrderOut(id=order.id, placed=order.placed, total=order.total, charge=order.charge)
