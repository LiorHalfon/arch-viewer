# 37. A rule inside one component is refused

Date: 2026-12-19

## Status

Accepted. Amends C18 and C20. Builds on ADR 0016 (rules files inside sub-packages), and
amends ADR 0018 and ADR 0020 (qualified names in a single package and in a workspace).

## Context

A qualified name can stand on both sides of a `forbidden` rule, so a rules file can say this:

```toml
[[archview.forbidden]]
from = "a.x"
to = "a.y"
```

`check` compares the imports between components and drops the ones inside a component before
any rule sees them. With `from app.a import y` in `app/a/x.py`, that rule never fired. `check`
printed `ok`, exited 0 and gave no notice.

ADR 0018 made a name that cannot be placed an error, because a rule that cannot fire must not
look like one that holds. Both names here can be placed. It is the pair that cannot fire.

The same silence covered `a.x` to `a`, `a` to `a.y` and `a` to `a`, `layers` and
`independent` lists that name two parts of one component, and
`[[archview.workspace.forbidden]]` with both ends in one package.

## Decision

- **A rule with both ends in one component is a `ConfigError`** (exit 2). The message names
  the file and both ends, and says to put the rule in a rules file inside that component. It
  covers `forbidden`, `layers` and `independent`, in the root file and in a nested one.
  ADR 0035 already refused such a rule with `indirect = true`; both now share one check and
  one message.

- **The same holds between workspace packages.** There the rule belongs in the package's own
  rules file.

- **So does a component granted a part of itself**, `a = ["a.y"]`. A grant that names parts
  limits an importer to them, so this reads as "in `a`, only `y` may be imported" and limits
  nothing. `a = ["a"]` still passes: it limits nothing and does not look as if it did.

- **`from = "*"` means every other component.** `to = "a.y"` fires for an import from `b`, and
  `a` may use its own parts. That was already so, and the docs now say it.

- **A `to` that is also a package outside the project is kept.** A component `openai` may wrap
  the package `openai`, and `openai.types` to `openai` then keeps the SDK out of one part of
  the wrapper. That rule can fire. A nested rules file counts the packages that any of the
  project's code imports, not only its own.

- **A component listed twice in `layers` is no rule against itself.** The other pairs in the
  list carry its meaning, and it passes as before.

## Rejected approaches

- **Making the rule work.** The rules inside a component already have a place, the rules file
  in its directory (ADR 0016), which also has `allowed`, cycles and a baseline for them. A
  second place would be able to contradict the first. The meaning is unclear too: `a` to
  `a.y` would include `y` importing its own modules.
- **A notice instead of an error.** `check` would still exit 0 on a rule that does nothing,
  and ADR 0018 chose an error for the same case.

## Consequences

- A rules file with such a rule goes from passing to exit 2. So does one whose rule fired in
  part: when `[archview.components]` makes a component of modules below `a.y`, `a.x` to `a.y`
  caught the imports into those modules and missed the rest. A rules file inside `a` catches
  all of them.
- A rules file inside a component also checks the cycles between its children, unless it sets
  `fail_on_cycles = false`.
- Known limitation: archview knows an outside package only from the imports of it. When
  nothing imports `openai` any more, `openai.types` to `openai` is read as a rule inside the
  component and refused. The rule `types` to `openai` in a rules file inside it has no such
  problem.
