"""The demo in examples/shop: business rules in the middle, frameworks at the edge, and one
cycle and one broken rule two levels down, in the checkout (ADR 0030)."""

import sys
from datetime import datetime
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from archview.cli import main
from archview.model.view import build_view
from archview.project import open_project, project_report

SHOP = Path(__file__).parent.parent / "examples" / "shop"
CHECKOUT = "shop.orders.checkout"


@pytest.fixture(scope="module")
def project():
    return open_project(SHOP)


def kinds(report):
    """A cycle's members in any order; a violation's (importer, imported) as reported."""
    return sorted(
        (p.kind, tuple(sorted(p.components)) if p.kind == "cycle" else p.components)
        for p in report.problems
    )


def edges(model, root: str, externals: bool = False) -> set[tuple[str, str]]:
    """The view's lines by short name, as the viewer draws them."""
    cut = lambda name: name.removeprefix(root + ".")  # noqa: E731
    return {(cut(e.source), cut(e.target)) for e in build_view(model, root, externals).edges}


def test_the_top_level_passes(project):
    report = project_report(project)
    assert report.problems == ()
    assert report.warnings == ()
    assert report.unused == ()


def test_the_checkout_has_one_cycle_and_one_broken_rule(project):
    [(_, checkout)] = project_report(project).scopes
    assert checkout.project == CHECKOUT
    assert kinds(checkout) == [
        ("cycle", ("discounts", "shipping")),
        ("not_allowed", ("receipt", "cart")),
    ]


def test_each_checkout_step_takes_the_order_from_the_one_before(project):
    assert edges(project.model, CHECKOUT) == {
        ("discounts", "cart"),
        ("discounts", "shipping"),
        ("shipping", "cart"),
        ("shipping", "discounts"),
        ("tax", "cart"),
        ("tax", "discounts"),
        ("tax", "shipping"),
        ("payment", "tax"),
        ("receipt", "payment"),
        ("receipt", "cart"),
    }


def test_the_business_rules_keep_their_parts_apart(project):
    assert edges(project.model, "shop.orders") == {
        ("checkout", "catalog"),
        ("checkout", "gateway"),
        ("checkout", "order"),
        ("place_order", "checkout"),
        ("place_order", "gateway"),
        ("place_order", "order"),
        ("place_order", "store"),
        ("store", "order"),
    }


TOP = {
    ("analytics", "api"),  # PostHog implements the API's Tracker: the API says what to track
    ("analytics", "posthog"),
    ("api", "fastapi"),
    ("api", "orders"),
    ("api", "pydantic"),
    ("api", "reports"),
    ("db", "orders"),
    ("db", "sqlalchemy"),
    ("main", "analytics"),
    ("main", "api"),
    ("main", "db"),
    ("main", "payments"),
    ("payments", "orders"),
    ("payments", "stripe"),
    ("reports", "orders"),
}


def test_the_business_rules_are_in_the_middle_and_the_frameworks_at_the_edge(project):
    assert edges(project.model, "shop", externals=True) == TOP


def test_the_business_rules_import_nothing_else(project):
    assert not any(source == "orders" for source, _ in edges(project.model, "shop", True))


def test_no_view_above_the_checkout_draws_a_cycle(project):
    assert build_view(project.model, "shop").cycles == ()
    assert build_view(project.model, "shop.orders").cycles == ()


def test_the_business_rules_run(monkeypatch):
    """The example is for reading, but its business rules import only the standard
    library, so they can run: the cycle and the free-shipping coupon must work."""
    monkeypatch.syspath_prepend(str(SHOP))
    from shop.db.memory import MemoryStore
    from shop.orders.checkout.cart import Cart
    from shop.orders.checkout.discounts import FREESHIP
    from shop.orders.checkout.tax import Priced, price
    from shop.orders.gateway import PaymentDeclined
    from shop.orders.place_order import place_order
    from shop.payments.fake import FakeGateway

    def cart(sku: str, quantity: int) -> Cart:
        c = Cart()
        c.add(sku, quantity)
        return c

    assert price(cart("mug", 2), None) == Priced(2400, 0, 499, 232, 3131)
    assert price(cart("tshirt", 2), None) == Priced(5000, 0, 0, 400, 5400)
    assert price(cart("tshirt", 2), "WELCOME10") == Priced(5000, 500, 499, 400, 5399)
    assert price(cart("mug", 2), FREESHIP) == Priced(2400, 499, 499, 192, 2592)
    big = cart("tshirt", 2)
    big.add("mug")
    assert price(big, FREESHIP) == Priced(6200, 0, 0, 496, 6696)  # it ships free anyway

    store, gateway, placed = MemoryStore(), FakeGateway(), datetime(2026, 11, 3)
    order, receipt = place_order(cart("mug", 2), None, "tok_visa", store, gateway, placed)
    assert order.total == 3131
    assert store.placed_in(2026, 11) == [order]
    assert gateway.charges == [("tok_visa", 3131)]
    assert "2 x Mug  $24.00" in receipt

    declined = MemoryStore()
    with pytest.raises(PaymentDeclined):
        place_order(cart("mug", 1), None, FakeGateway.DECLINED, declined, gateway, placed)
    assert declined.placed_in(2026, 11) == []


def test_a_card_that_needs_the_customer_to_confirm_is_not_paid(monkeypatch):
    """Stripe answers a card that needs 3-D Secure with a payment waiting on the customer,
    not an error, so the gateway must not hand back a charge for it."""
    monkeypatch.syspath_prepend(str(SHOP))
    waiting = SimpleNamespace(id="pi_1", status="requires_action")
    client = SimpleNamespace(
        v1=SimpleNamespace(payment_intents=SimpleNamespace(create=lambda params: waiting))
    )
    stripe = ModuleType("stripe")  # not installed: the example is never run
    stripe.StripeClient = lambda api_key: client  # type: ignore[attr-defined]
    stripe.CardError = type("CardError", (Exception,), {})  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "stripe", stripe)
    monkeypatch.delitem(sys.modules, "shop.payments.stripe", raising=False)
    from shop.orders.gateway import PaymentDeclined
    from shop.payments.stripe import StripeGateway

    with pytest.raises(PaymentDeclined):
        StripeGateway("sk_test").charge(2592, "pm_card_visa")


def test_check_fails_on_the_demo():
    assert main(["check", str(SHOP)]) == 1
