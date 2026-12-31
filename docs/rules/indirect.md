# Forbid indirect imports

Rules see direct imports. With `api` forbidden from `db`, `api -> billing -> db` passes,
and that is right for "go through a service". When `api` must not depend on `db` at all,
add `indirect = true`:

```toml
[[archkeep.forbidden]]
from = "api"
to = "db"
indirect = true
```

`check` then also fails on each import of `api` that leads to `db`, and draws the
shortest chain:

```
FORBIDDEN api -> db (indirect, 2 imports lead there) forbidden by [archkeep.forbidden]
  shop/api/routes.py:3  from shop.billing import invoice
    shop/billing/invoice.py:2  from shop.db import session
  ... and 1 more import leads there (--format json lists all)
```

- To fix it, drop the import that starts the chain, or invert one further along.
- `--format json` has `chains`: one chain of imports for each entry in `imports`, in the
  same order.
- An exception on any step cuts the chain. A baseline records the import that starts it.
- When an import leads there at runtime, you see that chain, even if one through
  type-checking-only imports is shorter.
- `to` may be a package outside the project, and either end may be
  [part of a component](components.md#naming-part-of-a-component).
- `from = "*"` checks every component except the one `to` is in, so one chain can fail
  for each component along it.
- A rule with both ends in one component is a `ConfigError`, unless `to` is also a package
  outside the project: then it means that package. So is `indirect` between the
  packages of a workspace, which archkeep cannot follow.
- `allowed`, `externals`, `layers` and `independent` look at direct imports only.

`archkeep why api db` shows the chain without any rule ([ADR 0035](https://github.com/LiorHalfon/archkeep/blob/main/docs/decisions/0035-a-forbidden-rule-can-follow-indirect-imports.md)).
