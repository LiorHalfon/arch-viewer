# Say why a rule matters

Give each component its one reason to change: what makes its code change. When a rule
breaks, `check` puts the two ends' reasons side by side, so the agent that broke it sees
what the import would tie together:

```
VIOLATION domain -> infra (1 import) not allowed by [archkeep.allowed.domain]
  shop/domain/order.py:4  from shop.infra.db import session
  why: domain changes when the business changes its rules.
       infra changes when we change how orders are stored.
       With this import, domain may have to change when we change how orders are stored.
  hint: domain may import only: nothing. Move the code that needs infra, go through an allowed component, or ask a human to change the rule.
```

`--format json` gives the same sentences as `reason`, one per line. The viewer shows them
on a broken line's hover card and in the rules panel.

- Write one reason per key, as "when ...". A list is an error: a component with two reasons
  to change is two components (the Single Responsibility Principle).
- A key may name a component or a package outside the project. The imported side's reason
  matters most, since it is what the import ties you to. So describe first what your
  components should not be tied to: the database, the web framework, a vendor.
- A reason explains and never decides. `allowed`, `externals` and `forbidden` stay the rules.
- A part uses its component's reason unless it has its own key. Quote a name with a dot, or
  TOML reads it as a table: `"domain.order" = "when ..."`, or `"i18n.ts" = "when ..."` for a
  TypeScript file.
- Reasons are optional. Once a file has the table, `check` warns about components without one
  and about keys that name nothing.
- Nested rules files take the table too, and a workspace takes
  `[archkeep.workspace.change_reason]` for its packages. `archkeep init` writes none
  ([ADR 0031](https://github.com/LiorHalfon/archkeep/blob/main/docs/decisions/0031-each-component-has-one-reason-to-change.md)).
