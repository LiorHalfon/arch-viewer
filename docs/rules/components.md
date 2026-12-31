# Choose what a rule names

## Naming part of a component

A component is the smallest thing `allowed` and `forbidden` name, so to the root file
`core` is one box. A **qualified name**, `component.part`, names one module or
sub-package inside it and everything below that:

```toml
[archkeep.allowed]
core   = []
plugin = ["core.ports", "core.types"]   # core's ports and types, nothing else of core

[[archkeep.forbidden]]
from = "app"
to   = "core.desk"                      # fires only on imports into core/desk/

[[archkeep.forbidden]]
from = "core.desk"                      # a part works on the `from` side too
to   = "openai"
```

**What a name means**

- The part after the component is the module path below it, written with dots. `core.ports`
  is `<package>.core.ports`. In TypeScript it is the `core/ports/` directory, and
  `core.ports.index.ts` names one file.
- `from = "*"` is every other component. With `to = "core.desk"`, `core` may still use its
  own `desk`.
- In Python, every dotted name in these places is a part of a component, since an outside
  name is always the top-level package. In TypeScript a dotted name is a part only when it
  starts with a component, so an npm name like `chart.js` stays an outside name.
- The same names work in `layers`, in `independent`, and in a nested rules file, relative to
  its own package.

**What a grant allows**

- A grant that names parts of `core` allows imports into those parts only. Any other import
  into `core`, including its own `__init__`, is a `VIOLATION`. The report names the part it
  reached (`plugin -> core.desk`), and the hint lists the parts that are allowed.
- A plain `core` allows all of `core`, but only on its own: next to qualified names it adds
  nothing.
- A qualified grant that no import reaches is listed under unused allowances, like any other.

**What is refused**, as a `ConfigError` with the file, the key and the name:

- A name archkeep cannot place: the first segment is not a component, the module does not
  exist, or `[archkeep.components]` gives it to another component.
- A rule with both ends in one component, such as `core.desk` to `core.ports` in
  `forbidden`, `layers` or `independent`, or `core = ["core.ports"]` in `allowed`. Put it in
  [a rules file inside `core`](sub-packages.md), as `desk` to `ports`. A `to`
  that is also a package outside the project means that package, and is fine
  ([ADR 0037](https://github.com/LiorHalfon/archkeep/blob/main/docs/decisions/0037-a-rule-inside-one-component-is-refused.md)).

`[archkeep.externals]` keys name whole components only. To say what part of a component may
import from outside the project, give that component
[a rules file of its own](sub-packages.md#what-a-sub-package-may-import-from-outside). A workspace reads
qualified names [the same way](workspaces.md#what-a-package-publishes)
([ADR 0018](https://github.com/LiorHalfon/archkeep/blob/main/docs/decisions/0018-qualified-names-in-a-single-package.md)).

## Modules at the root of a package

Each module directly in the project package is a component of its own, the same as
each child package. With `shop/wiring.py`, `shop/paths.py` and `shop/services/`,
`check` sees three components: `wiring`, `paths` and `services`. That matches the
import graph, but it hides a common smell. When `wiring` imports `services` and
`services` imports `paths`, the package root sits both above and below its child.
Read as directories, `shop` and `shop/services` form a cycle, but archkeep reports none.

To find these cycles at every level, fold each package's own modules into one box
named after the package:

```bash
archkeep cycles --fold-root-modules  # in shop: shop -> shop.services -> shop
archkeep graph --fold-root-modules   # the same box in the diagram
```

The flag changes what you see and no rule. To have `check` hold the root modules to a
rule, group them with `[archkeep.components]`:

```toml
[archkeep.components]
root = ["shop.wiring", "shop.paths"]
```

`check` then reports `CYCLE root -> services -> root`, and `cycles` without the flag
reports the same cycle. A new module at the root is a component nobody declared, so
`check` fails on it until someone adds it to the pattern or to `allowed`.

## Splitting a package into components

`[archkeep.components]` can split one package into several components:

```toml
[archkeep.components]
repos_interfaces = ["app.repos.interfaces"]
repos_sql = ["app.repos.sql"]
```

That leaves `app/repos/__init__.py` behind. While it imports nothing and nothing
imports it, it is not a component and needs no rule. Once it imports or is imported,
it is a component named `repos`, and `check` reports it as undeclared with a hint
naming the components that hold its modules. A rule kept for an `__init__` that needs
none gets a notice saying so.
