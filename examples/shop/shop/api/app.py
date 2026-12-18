"""The FastAPI app: its routers and its middleware, around what main chose."""

from fastapi import FastAPI

from shop.analytics.posthog import PostHogAnalytics
from shop.api.middleware import track_requests
from shop.api.routers import orders, products, reports
from shop.orders.gateway import PaymentGateway
from shop.orders.store import OrderStore


def create_app(store: OrderStore, gateway: PaymentGateway, analytics: PostHogAnalytics) -> FastAPI:
    app = FastAPI(title="Shop")
    app.state.store, app.state.gateway, app.state.analytics = store, gateway, analytics
    app.middleware("http")(track_requests)
    for router in (orders.router, products.router, reports.router):
        app.include_router(router)
    return app
