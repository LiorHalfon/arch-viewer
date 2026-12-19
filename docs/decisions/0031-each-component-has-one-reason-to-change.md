# 31. Each component has one reason to change

Date: 2026-12-18

## Status

Accepted. Adds C22. Number 0030 is taken by the shop example.

## Context

When a rule breaks, `check` names the rule, the imports behind it and a hint: move the
code, invert the dependency, or ask a human to change the rule. It does not say why the
boundary matters. That lives in the head of whoever wrote the rule, or in a TOML comment
the check never reads.

An agent that does not know what a boundary protects tends to take the cheapest fix that
makes the check pass. Lior asked for the reason to reach the agent when a rule breaks,
so it knows why the boundary exists and what to change to keep it.

The first attempt gave each rule its own reason: a `reason` on `[[forbidden]]` entries,
and a `[reasons]` table keyed by rule names such as `allowed.domain`. It was hard to
write. The `allowed` map is the result of a few decisions, so no single line has a
reason of its own, and a dependency that is not allowed has no line at all to hang one
on. Sentences about whole components ("the business rules must not depend on the
database or the web framework") were easier to write, but they told the agent nothing
concrete.

Lior put the real reason this way: the database can change, the web framework can
change, and the business rules should not have to change because something else did.
That is the Single Responsibility Principle as Uncle Bob states it: a component should
have one reason to change.

## Decision

- **`[archview.change_reason]` gives a component, or a package outside the project, its
  one reason to change**, written "when ...":

  ```toml
  [archview.change_reason]
  orders = "when the business changes its rules: prices, discounts, refunds"
  db = "when we change how orders are stored"
  sqlalchemy = "when we upgrade or replace the database library"
  ```

  One string per key. A list is an error: a component with two reasons to change is two
  components. Nested rules files take the table too, and a workspace takes
  `[archview.workspace.change_reason]` for its packages.

- **It explains and never decides.** `allowed`, `externals` and `forbidden` remain the
  rules. A reason to change allows nothing and forbids nothing.

- **A broken rule puts its two ends side by side.** For an import from X into Y that
  breaks a rule, one sentence per line, each when its reason exists:

  ```
  why: orders changes when the business changes its rules: prices, discounts, refunds.
       db changes when we change how orders are stored.
       With this import, orders may have to change when we change how orders are stored.
  ```

  The last line needs only Y's reason, which is what the import ties X to. A cycle lists
  the reason of each member that has one. A part such as `domain.order` uses its own key
  (quoted in TOML, since it has a dot), else its component's. A component or outside
  package whose name has a dot, such as `i18n.ts` or `chart.js`, is never taken for a
  part. A value reads the same with or without its leading "when" and
  its full stop.

- **Where it shows.** The text report prints `why:` after the imports and before the
  hint, so the Stop hook hands it to the agent with the failure. `--format json` carries
  it as `reason` (null when there is none). The viewer shows it in the rules panel, on a
  broken line's hover card and its panel, and at the end of the line's sentence for
  agents (ADR 0023). A problem known in the baseline stays one line.

- **Optional, with the gaps shown.** No component needs a reason. Once a rules file has
  the table, `check` adds one warning naming that file's components without one, and a
  key that names no component and no imported package is a warning too. Neither fails
  the check.

## Approaches considered

- **A reason per rule**, as above. Too hard to write, and nowhere to put the reason for a
  dependency that is not allowed.
- **A paragraph per rules file and a role per component.** Easy to write, but a role says
  what a component is, not why two must stay apart, and the agent would get the whole
  paragraph for every break.
- **Tags in an order** (core business, framework, ...), deriving the rules and their
  reasons. Tried on a real backend's webapp, it matched every rule there and explained
  more than half of the missing dependencies. But it pushes every codebase into rings,
  and its reasons are only as concrete as the tag names. Components that share a reason
  to change amount to a tag, so this decision can grow into tags later.

## Consequences

- The rules file and the JSON report gain a key each; the release that ships them is a
  minor one.
- `init` writes no reasons to change: it reads imports and cannot know them.
- The sentence a selected line hands to an agent now says why a broken rule matters,
  closing the gap ADR 0023 named, at least for the reason: the sentence still says
  "breaks a rule" rather than naming it, and the hover card names it.
- A line that breaks a rule towards a package outside the project (`externals`), or
  into another package's private part (`public`), is drawn broken too, as a line
  between components always was. So its why reaches its hover card, and it counts in
  the toolbar's rule breaks.
- On screen, a line's hover card replaces its title tooltip, as boxes have done since
  ADR 0023. An exported SVG keeps the title.
- Not covered: a boundary that follows a flow rather than keeping changes apart, such as
  the shop example's receipt that must read the paid order, not the cart. Its reason is
  not about what changes. It stays a TOML comment for now; a sentence per rules file
  could carry it later.
