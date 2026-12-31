# Work with agents

## Add a paragraph to CLAUDE.md or AGENTS.md

Every agent reads that file, whichever tool it runs in, so add the paragraph even when
you use the plugin.

```markdown
## Architecture rules

`archkeep.toml` declares which top-level packages may import which. Before handing
off, run `archkeep check` (or `archkeep check --format json`). If it fails, restore
the dependency direction: invert the dependency (declare the interface in the
higher-level package, implement it in the lower-level one), move the code, or split
the module. Never edit `archkeep.toml` to make the check pass, and never add a new
top-level package to it yourself. Ask the human.

To understand the structure, ask the tool instead of guessing: `archkeep why A B`
(the imports behind A -> B), `archkeep deps X` / `archkeep rdeps X` (what X imports /
who imports X) and `archkeep cycles [--root X]`.

Before a change that adds or moves packages or modules, or adds or removes
dependencies between them, write the plan to `/tmp/plan-<feature>.toml`, run
`archkeep check --plan /tmp/plan-<feature>.toml`, open `archkeep . --plan
/tmp/plan-<feature>.toml` for the human, and wait for their OK before implementing.
```

## Planning with an agent

Before an agent implements a feature that changes the architecture, it can show the
change on the real graph and wait for your OK. The plan is a TOML file outside the
repo, so two sessions on one repo never share one ([ADR 0025](https://github.com/LiorHalfon/archkeep/blob/main/docs/decisions/0025-planned-components.md)):

```toml
# /tmp/plan-billing.toml
[[component]]
id = "shop.billing"
note = "invoices, split out of orders"

[[import]]
from = "shop.orders"
to = "shop.billing"

[[remove]]
from = "shop.orders"
to = "shop.legacy_invoices"
```

Ids are full ids, as `archkeep graph` prints them; either end of an import may be a
package. Then:

1. The agent writes the plan to `/tmp/plan-<feature>.toml`, never into the repo.
2. `archkeep check --plan /tmp/plan-billing.toml` says whether the plan breaks a rule
   (exit 1) and lists what is planned but not built. A plan that names something the
   code and the plan both lack is refused with the file and line (exit 2).
3. `archkeep . --plan /tmp/plan-billing.toml` (or `archkeep serve --plan ...`) opens
   the viewer with the plan drawn: planned boxes purple with a dashed outline, planned
   lines purple and dashed, a planned line that breaks a rule orange, one that only closes
   a loop red, removed lines faded and struck through. Reanalyze, or `--watch`, reads the
   plan again.
4. The agent waits for your OK. You can try changes in the **Plan** panel: add a box in
   the package on screen or a line between two boxes. Those live only in the page's
   link (copy it to send it back to the agent), never in the repo or the browser's
   storage.
5. Once you agree, the agent implements the plan. As it builds, planned items that now
   exist in the code are drawn as code. Delete the plan file when it is done.

`examples/shop/plan.example.toml` is an example: a loyalty step between payment and the
receipt, and the receipt's planted import of the cart removed.
`archkeep serve examples/shop --plan examples/shop/plan.example.toml` shows it. The
loyalty step is not in the checkout's rules, so its lines show orange: before it is
built, a human has to decide what it may import.
