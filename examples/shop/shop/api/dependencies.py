"""What the routers are handed: the store, the payment provider and the tracker main chose."""

from typing import Annotated

from fastapi import Depends, Request

from shop.api.tracking import Tracker
from shop.orders.gateway import PaymentGateway
from shop.orders.store import OrderStore


def store(request: Request) -> OrderStore:
    return request.app.state.store


def gateway(request: Request) -> PaymentGateway:
    return request.app.state.gateway


def tracker(request: Request) -> Tracker:
    return request.app.state.tracker


def visitor(request: Request) -> str:
    """Who is asking: the X-Visitor header the web app sends, or else their address."""
    return request.headers.get("X-Visitor") or (request.client.host if request.client else "")


Store = Annotated[OrderStore, Depends(store)]
Gateway = Annotated[PaymentGateway, Depends(gateway)]
Tracking = Annotated[Tracker, Depends(tracker)]
Visitor = Annotated[str, Depends(visitor)]
