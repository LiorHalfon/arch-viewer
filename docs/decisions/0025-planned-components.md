# 25. Planned components: what an agent will add, shown before it is built

Date: 2026-12-13

The pizzeria this names became `examples/shop` (ADR 0030).

## Status

Accepted. Adds V24. Amended by ADR 0040: of the planned lines in a cycle, only those that
go against the flow are red.

## Context

An agent about to implement a feature usually knows which modules it will add and
which imports it will create. Until now the human saw that only after the code
existed, when a dependency the human would have refused is already written, tested and
woven into other changes. The review that matters most, "should this depend on that?",
came last.

The human already reviews the architecture in the viewer. What was missing was a way to
put the agent's intended changes on the real graph, next to the code, and to ask the
rules about them, before any code is written.

Lior also asked for isolation: two sessions, each with its own `archview serve` on the
same repo, must never see each other's plan.

## Decision

- **A plan is a TOML file outside the repo** (the docs use `/tmp/plan-<feature>.toml`),
  with three tables, each repeated:

  ```toml
  [[component]]          # id, note
  id = "shop.billing"
  note = "invoices, split out of orders"

  [[import]]             # from, to, note
  from = "shop.orders"
  to = "shop.billing"

  [[remove]]             # from, to, note
  from = "shop.billing"
  to = "shop.web"
  ```

  `note` is optional on all three. Ids are full ids, as in `archview graph`. Either end
  of an import may be a package, standing for everything below it.

- **Validation names the file and the line.** An unknown table or key (with the closest
  known one), a missing or empty value, a component outside the project or in a
  package that neither the code nor the plan has, a component inside a module, an
  import whose end is neither in the code (a third-party package counts as a `to`) nor
  in the plan, an import of itself, an entry listed twice, and a `[[remove]]` that
  matches no import in the code ("if it is gone already, delete this `[[remove]]`").
  `archview` exits 2 on any of them, like any other usage error.

- **Code plus plan is one model** (`model/plan.py`, `apply_plan`). Planned components
  become nodes, planned imports become imports, and removals take the matching imports
  out. Every view, layer, cycle, metric and rule then runs on that model unchanged, so
  a planned import that breaks a rule fails the rule, and a planned component missing
  from `[archview.allowed]` is undeclared, exactly as the code would be once built. A
  planned module gets the file it will have (`stations/slicer.py`, or the TypeScript id
  under the same source root) so the rules count it as a component.

- **What the code already has counts as built.** A planned component that exists, or a
  planned import the code already makes, is drawn and reported as code. The rest is
  listed as "planned, not built", for information only.

- **`archview check --plan PATH`** answers "does this plan break a rule?" with the usual
  report and exit code, plus a "planned, not built" section in text and a
  `planned_not_built` key in JSON. It refuses `--update-baseline` and `--stop-hook`,
  and a workspace root, where a plan would mean nothing.

- **`archview serve --plan PATH`** (and `archview . --plan PATH`) draws the plan: the
  server reads the file into memory, reads it again on Reanalyze and with `--watch`,
  and keeps the last good plan if an edit breaks it. View payloads mark
  `planned: true` on what the plan adds and `removing: true` on what it removes, only
  when true, so a view without a plan is byte for byte what it was. A line whose
  imports all go is added back to the drawing, marked removing and left out of the
  layout (`constraint=false`).

- **The viewer's own plan lives in the URL hash.** The Plan panel lists what the file
  has not built and adds boxes (in the package on screen) and lines (between boxes on
  screen). Each change goes to the server first, as `plan=<json>` in the plan file's
  shape, and is refused with the server's reason if it cannot be placed. Accepted, it
  goes into the hash, so a copied link carries it and the layout of a planned view is
  never written to `localStorage`. The server analyses the code plus the file plus the
  link's plan per request and keeps the last eight. A static snapshot (ADR 0022) has no
  server to ask, so the panel is hidden there and a link's plan is ignored.

- **Drawing.** Planned boxes are purple with a dashed outline whatever the colour
  scheme; planned lines purple and dashed. A planned line that breaks a rule or closes
  a cycle keeps the orange or red, since the problem is what the human must see.
  Removed lines are faded grey, dashed, with a strike across their count. The legend
  shows a Plan block while the view has any of these. Elements carry `data-plan="add"`
  or `data-plan="remove"`, and their sentences (ADR 0023) say
  `planned: slicer (module …) will be added` and `boxing imports dough … will be removed`.

- **Isolation.** A plan is held by one `ViewerState` (one server) and by the requests
  that name it; nothing is module-global, nothing is written to the repo, the plan
  file's folder or the browser's storage. Two servers on one repo share nothing; two
  tabs on one server share only the file plan, and each carries its own link plan.

## Consequences

- An agent can show its intended architecture change, get the human's OK on the real
  graph, then implement it, and `archview check --plan` tells it beforehand whether
  the rules allow it. The workflow is in `docs/06-using-archview-in-a-repo.md`.
- The pizzeria has an example, `examples/pizzeria/plan.example.toml`, that is never
  loaded unless named. Its slicer is undeclared in the stations rules, so its lines
  show orange: that is the honest picture of the plan.
- Once a plan is built, its `[[remove]]` entries fail validation; delete the plan (it
  is a working note in `/tmp`) or those entries.
- Not covered: removing a component, moving one, or planning rules changes. Rules stay
  the human's (AGENTS.md); a plan that needs a new rule shows the rule break, which is
  the question to ask the human.
