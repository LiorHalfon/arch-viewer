# shop

A small online shop's backend to try archview on. Customers order through a FastAPI
API, the business rules price each order and take the payment, and a monthly report
says how sales went.

```bash
archview examples/shop          # the viewer
archview check examples/shop    # fails, on purpose
```

Each top-level component has one job:

- `orders`: the business rules. What the shop sells, the checkout, and the two
  interfaces the edges implement, `OrderStore` and `PaymentGateway`. It imports nothing
  else in the shop.
- `db`: keeps the orders, in memory or in SQLite through SQLAlchemy.
- `payments`: takes the money, through Stripe or a fake for tests.
- `analytics`: how the shop tracks, through PostHog. It implements the API's `Tracker`.
- `api`: the FastAPI app, with its routers, schemas and middleware. It decides what to
  track, through the `Tracker` interface in `api/tracking.py`.
- `reports`: the monthly sales report, from the month's orders and its visitor count.
- `main`: picks the store, the payment provider and analytics, and builds the app.

The code is for reading. It imports FastAPI, SQLAlchemy, Stripe and PostHog, which are
not installed, so only the business rules can run.

Two problems are planted in the checkout (`shop/orders/checkout`), where each step
takes the order from the one before it:

- **A cycle:** shipping is free from $50 after discounts, so `shipping` asks
  `discounts`. The FREESHIP coupon is worth the shipping, so `discounts` asks
  `shipping`.
- **A broken rule:** the checkout's rules file says the `receipt` takes the order from
  `payment` only, but `receipt` imports `cart` for the product names. If the cart
  changes after payment, the receipt is wrong.

Everything above the checkout is clean. `tests/test_examples.py` keeps it that way.
