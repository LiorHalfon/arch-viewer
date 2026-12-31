# Rules inside a sub-package

A rules file sees only the direct children of the project's package. In `examples/shop`,
`orders` is one component, so the root file cannot tell the steps inside `orders/checkout/`
apart. To set rules between those, put another `archkeep.toml` in that directory:

```toml
# shop/orders/checkout/archkeep.toml
[archkeep]
fail_on_violations = true
fail_on_cycles = true

[archkeep.allowed]
cart = []
discounts = ["cart", "shipping"]
payment = ["tax"]
receipt = ["payment"]
shipping = ["cart", "discounts"]
tax = ["cart", "discounts", "shipping"]
```

`archkeep init --root shop.orders.checkout` writes this file from today's imports. When it
finds a cycle, it sets `fail_on_cycles = false` and names the cycle in a comment. For the
demo we then deleted `"cart"` from `receipt`, which is the rule it breaks, and switched
`fail_on_cycles` on. The root file does not change and still sees the checkout as part of
`orders`.

`init --root` works with `--externals`, which writes the nested file's
`[archkeep.externals]`. It refuses `--config`, `--exclude`, `--language` and `--tsconfig` with
exit 2, because a nested file has no key to record them.

## How a nested file is checked

- `check` prints each nested file as a section with its own count of problems. The exit code
  is 1 if any section fails.
- It checks the imports between the sub-package's own modules, and what they import from
  outside the project. The rules files above it check imports into the rest of the project,
  so a `forbidden` entry that names a module there gets an `unknown_component` notice.
- To say which parts of a sub-package others may reach, use
  [qualified names](components.md#naming-part-of-a-component) in the root file:
  `plugin = ["core.ports", "core.types"]`.
- A `forbidden` rule with `indirect = true` follows chains through the whole project, so it
  finds one that leaves the sub-package and comes back.
- Metrics and `fail_on_zones` count imports from and to the whole project, as the viewer
  does.
- `serve` draws the failing imports as dashed orange lines when you go into the sub-package,
  and lists the problems in the check panel. `--watch` reloads when a nested file changes.

## What to write in it

- **Rule keys only.** `package`, `language`, `tsconfig`, `source_roots`, `exclude`,
  `type_checking_imports`, `public` and `workspace` belong to the root, and setting one here
  is a `ConfigError`. The root's `exclude` and `type_checking_imports` apply here too.
- **Short names** (`payment`) in `allowed`, `forbidden`, `layers`, `independent` and
  `ignored`.
- **Short patterns** in `components` and `exceptions`: `payment.*` means
  `shop.orders.checkout.payment.*`. The full form works too.
- **Full names in an exception** for anything outside the sub-package, such as `openai`, or a
  step of a chain elsewhere in the project (`shop.billing.invoice`).
- **The sub-package's own `__init__.py`**, when it imports or is imported, is a component
  under its full name, `"shop.orders.checkout"`. Leave it out of `allowed` and `check`
  reports it as `undeclared`.
- **A baseline**, either with the `baseline` key, relative to this file, or as an
  `archkeep-baseline.json` next to it. `check --update-baseline` writes one per nested file.

## Nested files in larger setups

- A nested file may contain further nested files.
- In a workspace, a package's nested files are reported in that package's section. Run
  `init --root` on the package's directory, not the workspace root:
  `archkeep init packages/core --root core.engine`.
- A nested file that nothing checks gets an `unchecked_rules_file` notice. That happens when
  archkeep does not analyse its package (excluded, or not a package), or when it is in a
  workspace package without a rules file of its own. The second notice is in the
  `between packages` section.

A nested file cannot limit which modules in the rest of the project its components import;
use qualified names in the root file for that. `archkeep metrics` has no numbers per nested
file, but `check --format json` does. `[tool.archkeep]` in a nested `pyproject.toml` is not
read.

## What a sub-package may import from outside

The root's `[archkeep.externals]` judges a component as a whole. To say that only two
modules of a plugin may import its vendor's SDK, put the table in the plugin's own
rules file, keyed by its children:

```toml
# src/acme_openai/archkeep.toml
[archkeep]
externals_undeclared = "error"   # a new child must say what it imports from outside

[archkeep.externals]
images   = ["agents", "openai"]
language = ["agents", "openai"]
models   = []
pricing  = []
```

An import has to pass every file that covers it. The root decides what `acme_openai` may
import as a whole, and its own file narrows that per child. So a nested file can never allow
what the root does not: with `acme_openai = []` in the root's `[archkeep.externals]`, the
`openai` import in `language.py` fails whatever the nested file says.

Everything under [packages outside the project](reference.md#packages-outside-the-project) works the same
in a nested file, on the sub-package's children. `archkeep init --root src.acme_openai
--externals` writes the table from today's imports.

In the root's `[archkeep.externals]`, a key that names part of a component, such as
`"acme_openai.language"`, is a `ConfigError` that points here
([ADR 0021](https://github.com/LiorHalfon/archkeep/blob/main/docs/decisions/0021-externals-in-a-nested-rules-file.md)).
