"""Wire the shop together: pick the store, the payment provider and analytics, and build
the API. Start it with `uvicorn shop.main:app`. With SHOP_ENV=test it keeps the orders in
memory and takes no real money."""

import os

from shop.analytics.posthog import PostHogAnalytics
from shop.api.app import create_app
from shop.db.memory import MemoryStore
from shop.db.sqlite import SqliteStore
from shop.payments.fake import FakeGateway
from shop.payments.stripe import StripeGateway

TESTING = os.environ.get("SHOP_ENV") == "test"

store = MemoryStore() if TESTING else SqliteStore(os.environ.get("SHOP_DB", "sqlite:///shop.db"))
gateway = FakeGateway() if TESTING else StripeGateway(os.environ["STRIPE_KEY"])
analytics = PostHogAnalytics(
    project_key=os.environ.get("POSTHOG_KEY", ""),
    host=os.environ.get("POSTHOG_HOST", "https://us.posthog.com"),
    project_id=os.environ.get("POSTHOG_PROJECT", ""),
    personal_key=os.environ.get("POSTHOG_PERSONAL_KEY", ""),
    disabled=TESTING,
)
app = create_app(store, gateway, analytics)
