# 30. The demo is an online shop's backend

Date: 2026-12-18

## Status

Accepted. Replaces `examples/pizzeria` as the demo of ADRs 0022, 0024 and 0025.

## Context

`examples/pizzeria` was the demo the README's video, the public demo and the plan
example were made from. It was easy to follow, but nobody's code looks like a pizza
kitchen, and the demo is the first thing most people see of archview. Lior asked for a
demo that looks like the code visitors write at work: a database, a web API, analytics
and reporting, simple enough for anyone, and if possible taken from Uncle Bob's book.

A second need came from the work on tagging components by role (business rules,
framework, wiring). That work will be shown on this demo, so each top-level component's
role has to be plain from its name and its imports.

## Decision

- **`examples/shop`: a small online shop's backend.** It grows from the Open-Closed
  chapter of *Clean Architecture*, where a financial summary on a web page must also
  be printed as a report: here the monthly sales report comes as data from the API and
  as a page to print. The code, names and comments are our own.
- **The roles are plain at the top.**
  - `orders` holds the business rules, including the checkout and the two interfaces
    the edges implement, `OrderStore` and `PaymentGateway`. It imports nothing else in
    the shop and no third-party package.
  - `db` (in memory, or SQLite through SQLAlchemy), `payments` (Stripe, or a fake),
    `analytics` (PostHog) and `api` (FastAPI and pydantic) sit at the edge, each
    importing its own framework.
  - `reports` imports only `orders`; the API hands it the visitor count from analytics.
  - `main` wires them together.

  The top-level rules allow exactly these imports, and `tests/test_examples.py` pins
  each one, the third-party ones included.
- **The problems are two levels down**, in `shop.orders.checkout`, as the pizzeria's
  were in the kitchen's stations, so the video goes down a level at a time to find
  them. The checkout's steps each take the order from the one before:
  cart → discounts ↔ shipping → tax → payment → receipt.
  - The cycle: shipping is free from $50 after discounts, and the FREESHIP coupon is
    worth the shipping, so `discounts` and `shipping` import each other.
  - The broken rule: the checkout's own `archview.toml` lets `receipt` import only
    `payment`, but it imports `cart` for the product names.
  - Every view above the checkout is clean.
- **Real imports, never run.** The code imports FastAPI, pydantic, SQLAlchemy, Stripe
  and PostHog, written against their current APIs, but none is installed and the
  example has no `pyproject.toml`. archview reads imports of packages that are not
  installed, so the external packages view shows each framework beside the component
  that uses it. SQLAlchemy is there rather than `sqlite3` because that view leaves out
  the standard library. The business rules import only the standard library, so a
  test runs them.
- **Old links to the demo open its top.** The v0.8.0 PyPI page and posts link to
  `#/pizzeria.kitchen.stations`. A static demo used to answer a view it has no answer
  for with an error. Now any such link opens the demo's top view (`bakedPlace` in
  `ui/snapshot.js`). The live server is unchanged.
- **The plan example** adds a `loyalty` step between payment and the receipt, and
  removes the receipt's import of the cart.

## Consequences

- Everything that named the pizzeria now names the shop: the video, the public demo,
  the plan example and its goldens, the README, `docs/06` and `docs/metrics.md`. The
  older ADRs that name the pizzeria say so in one line and are otherwise unchanged.
- The video's tall crops were widened for the shop's graphs, and Find now types any
  word in the same 15 frames.
- The PyPI page shows the README of the release it was built from, so it still
  describes the pizzeria until a release after this change.
- The metrics now show something worth reading: `analytics` is in the zone of pain,
  because five modules import it directly and it offers no interface.

## Amendment, 2026-12-19: the API owns the tracking interface

The API imported `analytics` in four modules, for the `PostHogAnalytics` type and the
event names. Lior asked for the API to own what is tracked, and `analytics` only how and
with which service.

- `api/tracking.py` holds the event names the API records and a `Tracker` interface
  (`track`, `visitors`). `PostHogAnalytics` implements it, and `main` wires it in, the way
  `db` and `payments` implement the business rules' interfaces.
- The arrow turns round: `analytics = ["api"]` and `api = ["orders", "reports"]`. The
  reasons to change follow: `analytics` changes with how we track or the service we track
  with, `api` with the web API, what we track, or the web framework.
- `analytics` leaves D = 1.00 for 0.50, imported only by `main`.
- If more components come to need tracking, the interface would move to a component of
  its own that they all import, and `analytics` would still own only the how.
