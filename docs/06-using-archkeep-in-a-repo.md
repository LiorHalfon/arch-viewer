# Using archkeep in a repo (requirement G3)

## Install once

```bash
uv tool install archkeep
cd ~/git/some-repo && archkeep .                 # opens the viewer (same as `archkeep serve .`)
```

To run it without installing, `uvx archkeep check`.
To stay on one minor line, ask for it: `uv tool install 'archkeep~=0.12.0'` is the
newest 0.12.x. To move to a newer release:

```bash
uv tool upgrade archkeep
uvx archkeep@latest check
```

The latest from main, before it is released, installs from GitHub:
`uv tool install git+https://github.com/LiorHalfon/archkeep`. Each release also moves
the git tags `latest` and `v0.12` (the newest 0.12.x), for `...archkeep@latest`.

From a checkout of this repo, `uv tool install --editable .` puts `archkeep` on the PATH
with your edits live.

## Moving from archview

archkeep was called archview, and `arch-viewer` on PyPI, before 0.12.0 (ADR 0049). Your rules
keep working under their old names, and `check` lists the files to rename. A later release
will stop reading them.

1. Install it under its new name:

   ```bash
   uv tool uninstall arch-viewer    # or archview, if you installed it from GitHub
   uv tool install archkeep
   ```

2. In each repo, rename the files and what is inside them:

   ```bash
   git ls-files '*archview.toml' '*archview-baseline.json' | while read -r f; do
     new="$(dirname "$f")/$(basename "$f" | sed 's/archview/archkeep/')"
     git mv "$f" "$new"
     perl -pi -e 's/archview/archkeep/g' "$new"
   done
   ```

   Rules in `pyproject.toml` stay there: change each `[tool.archview` to `[tool.archkeep`.
3. In a GitHub workflow, change `LiorHalfon/arch-viewer` to `LiorHalfon/archkeep`. GitHub does
   not redirect actions, so the old line fails. An action's `version` has to be 0.12.0 or later.
4. In `.pre-commit-config.yaml`, change the `repo` and the `id`, and run `pre-commit autoupdate`.
   The old ones still work.
5. For the Claude Code plugin, run `claude plugin marketplace remove arch-viewer`, then
   [install it again](#claude-code-plugin).
6. Change the commands in the repo's `CLAUDE.md` or `AGENTS.md` from `archview` to `archkeep`.

## Which folder to point it at

The project's folder, usually `.`. A package's own folder works too, and means the same
(ADR 0034):

```bash
archkeep ~/git/some-repo                    # the package in it, or in its src/
archkeep ~/git/some-repo/src/shop           # the same package, with the repo's rules
archkeep ~/git/some-repo/src/shop/orders    # all of shop, opened at shop.orders
```

- **Several packages in one folder:** `--package NAME` picks one. It also finds the ones
  archkeep does not look for by itself: `tests`, `docs`, and names that start with an
  underscore, such as pytest's `_pytest`.
- **A repo with an `__init__.py` at its root** is read as a project when it has a
  `pyproject.toml`, `setup.py`, `setup.cfg` or `.git`. Without one, the folder is taken
  for a package; `--package NAME` names the one inside.
- **A file that is not valid Python 3, or that cannot be decoded,** is left out: its module
  is drawn with no imports, and a warning names the file, the line and the reason. `check`
  still exits 0 when nothing else is wrong, and its last line says how many files it could
  not read. For a file you mean to keep as it is, add it to `exclude`.

## TypeScript

A `tsconfig.json` at the repo root makes archkeep read TypeScript (or `language =
"typescript"` / `--language typescript`). It needs Node.js on the PATH and the
project's own dependencies installed (`npm install`): archkeep uses the repo's
`typescript` package, so imports resolve exactly as `tsc` resolves them.

- Another tsconfig: `tsconfig = "server/tsconfig.json"` or `--tsconfig`.
- Monorepos: point archkeep at one package (`archkeep packages/core`).
- Names are paths with their extension: `archkeep why components/ui utils`,
  `archkeep graph --root myapp/components`, `[archkeep.components]` patterns like
  `"myapp/features/**"`, and file components are quoted keys (`"i18n.ts" = []`).
- `type_checking_imports` applies to `import type`.

Loading the repo's `typescript` means running code from its `node_modules` (the one
carve-out from "static analysis only", N2; the repo's own sources are parsed, never
executed). Analyse repos you trust, as you would before running `npm install` or
`tsc` in them. In a hoisted monorepo the package need not be in that package's own
`node_modules` — the lookup walks up the directories, as Node's does.

A stray root `tsconfig.json` in an otherwise-Python repo (a monorepo with a JS
frontend, say) is enough to make archkeep read it as TypeScript; say `language =
"python"` or `--language python` to override. This is a footgun worth knowing about
before it surprises you.

Only what the tsconfig's `include` covers is analysed — build scripts, sandboxes and
anything else outside it are invisible to archkeep. That is intentional (it is what
`tsc` itself would compile), but it is easy to forget when a file "should" show up
and does not.

Abstractness (`A` in `archkeep metrics`) reads low across a React/TypeScript app: it is
the share of exported classes, interfaces and functions that are abstract classes or
interfaces with a function in them, and a UI-heavy codebase has few of those, so most
components land in the "zone of pain". That is expected for this kind of app, not a defect — the useful signal is the
direction of dependencies and the cycles, not the zone column.

## Adopt it

```bash
cd ~/git/some-repo
archkeep init            # writes archkeep.toml from today's imports
archkeep check           # passes straight away
```

Then open `archkeep.toml` and **delete the dependencies that should not exist**. From
then on the check fails until the code matches the design. Then say what makes each
component change ([below](#saying-why-a-rule-matters)), and `check` tells whoever breaks
a rule what the import would tie together. To try rules without
touching a repo, keep them elsewhere: `archkeep init <repo> --config /tmp/rules.toml`
and `archkeep check <repo> --config /tmp/rules.toml`.

Exit codes: `0` pass, `1` failing problems, `2` the check could not run.

### Let an agent set it up with you

With the [Claude Code plugin](#claude-code-plugin) installed, ask the agent to "set up
archkeep in this repo". Its skill `set-up-archkeep` takes the agent through the steps above
and stops for you in the middle:

1. It runs `archkeep init`, opens the viewer and reads the cycles.
2. It sends you one message: the dependencies it would forbid, with the line behind each, a
   draft of each component's reason to change, and where the check could run.
3. After you answer, it writes the rules, turns `fail_on_cycles` on, records today's
   problems in a [baseline](#legacy-code-baseline) and adds the check to your CI.

It does not fix the code. If you tell it not to ask anything, it forbids nothing and lists
what it doubts in its report.

## Run the check in one step

Agents sometimes break the architecture, and so do people, so run the check where nobody
can skip it. There are three places, and each takes one step. All of them need rules in
the repo first (above).

### GitHub Actions

Add one line after the checkout:

```yaml
# .github/workflows/archkeep.yml
name: archkeep
on: [push, pull_request]
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: LiorHalfon/archkeep@latest
```

TypeScript needs Node and the repo's own packages, so install them between the two:

```yaml
      - uses: actions/setup-node@v7
        with:
          node-version: 24
      - run: npm ci
```

- The ref picks the version of archkeep too. `@latest` is the newest release, `@v0.12` the
  newest 0.12.x, and `@v0.12.0` is always that one. Pin one if a new release should not be
  able to change the result of a build.
- `path` checks another directory, such as one package of a monorepo, and `version` runs
  another release:

  ```yaml
      - uses: LiorHalfon/archkeep@latest
        with:
          path: packages/core
          version: 0.12.0
  ```

### pre-commit

In `.pre-commit-config.yaml`:

```yaml
repos:
  - repo: https://github.com/LiorHalfon/archkeep
    rev: v0.12.0
    hooks:
      - id: archkeep
```

- `pre-commit autoupdate` moves `rev` to the newest release. Don't write `latest` there:
  pre-commit keeps the first copy it fetches of a `rev`, so it would never move.
- It runs when Python, TypeScript or JavaScript files changed, or the rules, a
  `tsconfig.json`, a `package.json` or `pyproject.toml`, and it always checks the whole
  repo. Other commits skip it.
- archkeep needs Python 3.12 or newer, and pre-commit builds the hook with the Python it
  runs on itself. If that one is older, the install fails with `requires a different
  Python`. Name a newer one under `id`: `language_version: python3.12`.
- For another directory, add `args: [packages/core]` under `id`.
- TypeScript needs Node on the PATH and the repo's `npm install`, as everywhere.

### Claude Code plugin

With `archkeep` installed ([above](#install-once)), in a Claude Code session:

```
/plugin install archkeep --marketplace LiorHalfon/archkeep
```

or from a shell:

```bash
claude plugin install archkeep --marketplace LiorHalfon/archkeep
```

The plugin runs the check each time the agent stops, and hands a failure back to it with
the file, the line and a way to fix it.

- It blocks the stop only when the check fails, and lets the agent stop the second time
  in a row, so a problem that needs a human cannot trap it.
- It never blocks when the check cannot run, such as on a broken rules file.
- It does nothing when archkeep is not installed, or in a repo without rules, so it is
  safe to have on everywhere.
- It checks the root of the repo, even when the agent has changed directory. When the
  root has no rules, it checks the directory the agent is in.
- It brings two skills. `set-up-archkeep` adopts archkeep in a repo
  [with you](#let-an-agent-set-it-up-with-you). `architecture-rules` is the paragraph
  [below](#paragraph-for-the-repos-claudemd--agentsmd), which the agent loads when the
  check fails or before it changes the architecture.

To turn it on for everyone who works in a repo, run these two there and commit the
`.claude/settings.json` they write. Each person then runs the second one once:

```bash
claude plugin marketplace add LiorHalfon/archkeep --scope project
```

```bash
claude plugin install archkeep@archkeep --scope project
```

On Claude Code older than 2.1.292, which has no `--marketplace`, use the same two commands
without `--scope project`.

## Rules reference

```toml
[archkeep]
package = "shop"                      # default: the only package found
source_roots = ["src"]                # default: discovered
exclude = ["**/migrations/**"]        # file globs left out of everything
ignored = ["scripts"]                 # components not checked
type_checking_imports = "include"     # default; "ignore" checks runtime imports only
externals_undeclared = "error"   # optional: close [archkeep.externals] (default "allow")
fail_on_violations = true
fail_on_cycles = true
layers = ["api", ["billing", "shipping"], "domain"]   # no importing upwards; peers independent
independent = [["billing", "shipping"]]               # these may not import each other
# baseline = "archkeep-baseline.json"                 # default location, used when present

[archkeep.allowed]                    # component -> components it may import ("all" = anything)
api = ["domain", "billing", "shipping"]
domain = []

[archkeep.externals]                  # component -> packages *outside* the project it may import
llm = ["openai"]                      # a missing component here is unconstrained - no error
ports = []                            # "may reach nothing outside the project"

[[archkeep.forbidden]]                # checked even when `allowed` says "all"
from = "domain"
to = "api"

[[archkeep.forbidden]]                # "from" also takes "*" (every component); "to" may
from = "*"                            # name a package outside the project, PyPI or npm
to = "openai"

[[archkeep.forbidden]]
from = "domain"
to = "sqlalchemy"
indirect = true                       # default false: also fail when domain leads there through other code

[[archkeep.exceptions]]               # module-level exemptions, always with a reason
importer = "shop.billing.legacy"
imported = "shop.api.schemas"
reason = "TT-123"

[[archkeep.exceptions]]               # kind narrows what is exempted; omit it to exempt any import
importer = "shop.screens"
imported = "shop.api"
kind = "type_only"                    # exempts only a type-checking-only import; a value import still fails
reason = "a screen may name the shape of a prop it receives, never call the API"

[archkeep.change_reason]              # optional: each component's one reason to change
domain = "when the business changes its rules"
api = "when the HTTP API changes"
openai = "when the model vendor changes its API"   # outside packages too

[archkeep.components]                 # dotted globs; a package pattern covers its subtree
adapters = ["shop.db", "shop.http_*"]

[archkeep.metrics]
threshold = 0.3                       # distance from the main sequence counted as healthy
fail_on_zones = ["pain"]              # optional: fail when a component enters a zone
ignore = ["common"]
```

Unknown keys are errors with a suggestion.

### Saying why a rule matters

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

- One reason per key, written "when ...". A list is an error: a component with two
  reasons to change is two components (the Single Responsibility Principle).
- A key may name a component or a package outside the project. The imported side's
  reason does most of the work, since it is what the import ties you to, so describe
  first what your components should not be tied to: the database, the web framework, a
  vendor.
- It explains and never decides: `allowed`, `externals` and `forbidden` stay the rules.
- A part uses its component's reason unless it has its own key. Quote a name with a
  dot, or TOML reads it as a table: `"domain.order" = "when ..."`, and the same for a
  TypeScript file component, `"i18n.ts" = "when ..."`.
- Reasons are optional. Once a file has the table, `check` names the components it
  leaves without one in a warning, and a key that names nothing is a warning too.
- Nested rules files take the table too, and a workspace takes
  `[archkeep.workspace.change_reason]` for its packages. `archkeep init` writes none
  (ADR 0031).

`[archkeep.allowed]` and `[archkeep.externals]` sit next to each other in every rules
file and mean opposite things for the same shape of gap. **A component missing from
`allowed` fails the check** - a new top-level package is a human decision, so an agent
that adds one has to ask. **A component missing from `externals` is unconstrained** -
no error, nothing reported, that component may import anything outside the project.
`[archkeep.externals]` reads like a fence; it is an opt-in allow-list, live only for
the components you have already listed. `check` narrows that gap where it can: a
package that *is* named in the table for some component, but is also reached by a
component that is not a key at all, gets a `partial_externals` notice naming both -
"`[archkeep.externals]` allows `openai` for `llm`, but `checkout` also imports it and
is unconstrained." The notice only fires for a package the table already names, so a
repo with thirty third-party dependencies and two constrained components gets at most
two lines, not thirty; a package nothing imports yet is invisible to it regardless.

Set `externals_undeclared = "error"` beside the table once adoption is done, and the
asymmetry above goes away: every component that imports anything outside the project
must then be a key of `[archkeep.externals]`, exactly as `allowed` already requires -
a component that is not gets a failing `undeclared_externals` problem. The default
stays `"allow"` so a repo can adopt `[externals]` one component at a time instead of
having to enumerate every third-party package on day one; any other value is a
`ConfigError`, so a typo cannot read as "off". In a workspace, set it in each
package's own rules file - the root's bare `[archkeep]` table is a `ConfigError` if
it names this key, for the same reason `type_checking_imports` is, below.

A rule may also name a package outside the project - a PyPI or npm dependency, or a
sibling package in a workspace; archkeep cannot tell those two apart from one
package's model alone (ADR 0011). `[[archkeep.forbidden]]` can target one too, and the
rule is enforced whether or not `[archkeep.externals]` declares anything. `from`
always names a component (or `"*"`); an outside name there is a `ConfigError`, since
nothing archkeep can see imports *out of* a third-party package. Naming a stdlib
module in `to` is a separate `ConfigError`, since the extractor already drops stdlib
imports from the graph and such a rule could never fire. A component of your own with a
stdlib module's name is not refused: with `app/queue.py` in the project, `to = "queue"`
means that component, and so does a part of it, `to = "queue.worker"`. The check is
skipped for a repo that has declared `language = "typescript"` or a `tsconfig`, since
npm has packages named `queue` or `string` that collide with Python stdlib module
names. `[archkeep.externals]` names only packages outside the project, so there a stdlib
name is refused even when a component has it too. `archkeep init --externals` writes
`[archkeep.externals]` from today's imports, the same freeze-then-delete starting point
`init` already gives `[archkeep.allowed]`; a plain `archkeep init` leaves the table out.

`type_checking_imports` defaults to `"include"`: a type-only import (`if
TYPE_CHECKING:` in Python, `import type` in TypeScript) is checked exactly like a
runtime one, because it is still a reason one file cannot be understood without the
other. Set it to `"ignore"` to check runtime imports only. In a workspace, set it in
each package's own rules file - the root's bare `[archkeep]` table is a `ConfigError`
if it names this key, since the root config is never consulted per-package.

An exception can be narrowed to type-only imports with `kind = "type_only"`, so it
exempts only an import whose `type_checking` flag is set - a value import between
the same importer and imported still fails. Leave `kind` out to exempt any import
between the pair, exactly as before this key existed. Any other value is a
`ConfigError`, so a typo cannot silently widen an exception. `kind` works the same
way in `[[archkeep.workspace.exceptions]]` (below).

### Forbidding indirect imports too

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
  [part of a component](#naming-part-of-a-component).
- `from = "*"` checks every component except the one `to` is in, so one chain can fail
  for each component along it.
- A rule with both ends in one component is a `ConfigError`, unless `to` is also a package
  outside the project: then it means that package. So is `indirect` between the
  packages of a workspace, which archkeep cannot follow.
- `allowed`, `externals`, `layers` and `independent` look at direct imports only.

`archkeep why api db` shows the chain without any rule ([ADR 0035](decisions/0035-a-forbidden-rule-can-follow-indirect-imports.md)).

### Naming part of a component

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

- The part after the component is the module path below it, written with dots:
  `core.ports` is `<package>.core.ports`, and in TypeScript `core.ports` is the
  `core/ports/` directory (`core.ports.index.ts` names one file).
- A grant that names parts of `core` admits only imports into those parts. An import
  anywhere else in `core`, including `core`'s own `__init__`, is a `VIOLATION` whose
  hint lists the parts that are allowed, and the report names the part it reached
  (`plugin -> core.desk`). A plain `core` beside qualified ones adds nothing; a plain
  `core` alone still allows all of `core`.
- A qualified grant that no import reaches is listed under unused allowances, like
  any other grant.
- A qualified name that archkeep cannot place is a `ConfigError` (exit 2) naming the
  file, the key and the name: a first segment that is not a component, a module that
  does not exist, or one that `[archkeep.components]` assigns to another component.
  In Python every dotted name in these places is read as qualified, since an outside
  name is always the top-level package. In TypeScript a dotted name is qualified only
  when it starts with a component, so an npm name like `chart.js` stays an outside name.
- A rule checks the imports between components, so one with both ends in the same component
  is a `ConfigError` too: `core.desk` to `core.ports` in `forbidden`, `layers` or
  `independent`, or `core = ["core.ports"]` in `allowed`. Put it in a rules file inside
  `core`, as `desk` to `ports` (*Rules inside a sub-package*, below). A `to` that is also a
  package outside the project means that package, and is fine. See ADR 0037.
- `from = "*"` is every other component. With `to = "core.desk"`, `core` may still use its
  own `desk`.
- The same names work in a nested rules file, relative to its own package, and in
  `layers` and `independent`.

This is the same meaning a workspace gives `server = ["core.ports"]` (below); the two
modes share one implementation. `[archkeep.externals]` keys still name whole
components; to say what part of a component may import from outside the project, give
that component a rules file of its own (*What a sub-package may import from outside*,
below). See ADR 0018.

### Modules at the root of a package

Each module directly in the project package is a component of its own, the same as
each child package. With `shop/wiring.py`, `shop/paths.py` and `shop/services/`,
`check` sees three components: `wiring`, `paths` and `services`. That matches the
import graph, but it hides a common smell. When `wiring` imports `services` and
`services` imports `paths`, the package root sits both above and below its child.
Read as directories, `shop` and `shop/services` form a cycle, and archkeep reports a
DAG.

To find these cycles at every level, fold each package's own modules into one box
named after the package:

```bash
archkeep cycles --fold-root-modules   # in shop: shop -> shop.services -> shop
archkeep graph --fold-root-modules    # the same box in the diagram
```

The flag is a lens and changes no rule. To have `check` hold the root modules to a
rule, group them with `[archkeep.components]`:

```toml
[archkeep.components]
root = ["shop.wiring", "shop.paths"]
```

`check` then reports `CYCLE root -> services -> root`, and `cycles` without the flag
reports the same cycle. A new module at the root is a component nobody declared, so
`check` fails on it until someone adds it to the pattern or to `allowed`.

### Splitting a package into components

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

## Test code under the rules

**Use `source_roots = ["src", "."]`, not `["src", "tests"]`.** A `source_roots`
entry outside `package` becomes a component when it is a package: `tests/` is a
Python package (it has an `__init__.py`), and a package is rooted at the directory
*above* it, not at itself - so the entry that makes `tests/` contribute is `"."`,
the repo root, not `"tests"`. `["src", "tests"]` looks right and contributes
nothing at all; archkeep warns about it (`empty_source_root`) but the fix is the
spelling, not the warning.

With `source_roots = ["src", "."]`, `tests/test_live.py` becomes module
`tests.test_live` in component `tests`, exactly as if it lived under `src/`. It is
now something a rule can name - the reporter's case that motivated this feature:
a core package must never import a plugin, except one test that legitimately wires
the real vendor.

```toml
[archkeep]
package = "core"
source_roots = ["src", "."]

[archkeep.allowed]
core  = []
tests = ["core"]

[[archkeep.forbidden]]                # no test may import a plugin
from = "tests"
to = "openai"

[[archkeep.exceptions]]               # except this one, which wires the real vendor
importer = "tests.test_live"
imported = "openai"
reason   = "integration test against the real vendor SDK"
```

A bare `.py` file sitting directly under a configured root does not become a
component - only a package does, since grimp graphs packages and a loose module has
nothing to name. `--hide-tests` still removes `tests` and its conventional
siblings from the viewer and from `graph`, for the production-only picture; it does
not affect what `check` enforces.

Adding a root this way can turn modules that were previously invisible into
components. If `[archkeep.allowed]` already exists, those new components fail as
`undeclared` until you name them - run `archkeep init --force` to regenerate the
table with them included, then edit it down. See ADR 0015.

**`"."` contributes every top-level directory that holds `.py` files, not only
`tests/`.** Zero-config discovery skips `venv`, `build`, `node_modules` and the
rest of its own list (plus dotfiles and `_private` names); an explicit root does
not, because skipping `tests` there is exactly why `tests/` is invisible without
one. On a typical repo the same rule reaches `scripts/`, `examples/`,
`migrations/` or `alembic/` too, each becoming an `undeclared` component the
moment `[archkeep.allowed]` exists. Keep one out of the rules with
`ignored = ["scripts"]`, or drop its files entirely with `exclude`.

## Workspace mode

A `[archkeep.workspace]` table at the repo root turns several packages — Python,
TypeScript, or a mix — into one architecture: each keeps its own rules file for what
happens inside it, and a second table declares what may cross between them.

```toml
[archkeep.workspace]
packages = ["core", "plugins/openai", "server", "web"]   # paths relative to this file
fail_on_violations = true            # default true
fail_on_cycles = true                # cycles *between* packages; default true
baseline = "archkeep-baseline.json"  # optional, for the cross-package rules only

[archkeep.workspace.allowed]         # keyed by package name (each package's own Project.package)
core    = []
openai  = ["core"]
server  = ["core", "openai"]
web     = []

[[archkeep.workspace.forbidden]]
from = "web"
to   = "openai"

[[archkeep.workspace.exceptions]]
importer = "server.wiring"
imported = "openai"
reason   = "the composition root builds the plugins from settings"
```

`allowed`, `forbidden` and `exceptions` are the same tables as a single package's
rules file, just keyed by package name instead of component name; `"all"` and the
`from = "*"` wildcard work the same way.

A cross-package import is an outside edge (ADR 0011) — each package already sees a sibling as
a plain external, since it cannot tell a workspace sibling from a third-party
dependency on its own. archkeep attributes that outside name back to the sibling by
matching it against the sibling's aliases: its top-level module name (Python), its
`package.json` `name` with and without the `@scope/` prefix (TypeScript), or, for a
TypeScript `../`-relative import, the sibling whose directory contains the resolved
file. A name that matches no sibling is an ordinary third-party dependency, governed
by that package's own `[archkeep.externals]` if it has one.

That also means `externals_undeclared = "error"` in a **member's** own rules file
reaches sibling packages too: a member sees a sibling it imports as an outside edge,
same as a PyPI or npm one, so closed mode there demands the member declare every
sibling it reaches, not just its third-party dependencies.

### What a package publishes

By default a sibling may reach any part of a package it is allowed to import. A
package narrows that by naming its contract in **its own** rules file:

```toml
# core/archkeep.toml
[archkeep]
package = "core"
public  = ["ports", "types"]   # component names, as in [archkeep.allowed]
```

Now `openai = ["core"]` at the root means core's `ports` and `types` only. Reaching
anything else is a `PRIVATE` problem naming the file, the line, and what core does
publish. The contract lives with the package that owns it, so adding a sixth plugin
needs no new rule.

Three things follow from that:

- **No `public` key means the whole package is public**, so every workspace written
  before this keeps its meaning. `public = []` means it publishes nothing.
- **A grant may narrow further** with a qualified name — `server = ["core.ports"]`
  allows core's ports and nothing else of core. A single package's rules file reads
  qualified names the same way (*Naming part of a component*, above).
- **A grant may not widen.** Naming a component its owner does not publish is an
  error at load time, not a silent no-op, because `public` would override it. Use
  `[[archkeep.workspace.exceptions]]`, which requires a written reason, for a
  deliberate one-off.

A `[[archkeep.workspace.forbidden]]` rule may name a part as well, on either side.
`to = "core.model"` fires only on imports that reach core's `model`, and
`from = "plugin.adapter"` only on imports made in plugin's `adapter`. Such an import
is reported once, as `FORBIDDEN`, and not again as a violation. A qualified name is a
package, a dot, and one of that package's components, the same names `public` uses.
In TypeScript a component is a directory or a file below the package's source root,
written with a dot after the package: `core.ports`, `core.index.ts`. A qualified name
whose package or component does not exist, in `allowed` or in `forbidden`, stops the
check with exit 2. So does a rule with both ends in one package (`core.ports` to
`core.model`), which belongs in that package's own rules file (ADR 0037).
A plain name in `forbidden` that is not a package gets an
`unknown_component` notice, since the rules between packages only see imports between
them.

Outside a workspace `public` does nothing, and `check` says so rather than ignoring it.

The component an import reaches is resolved, never guessed: for Python by analysing
the sibling packages together, which sees past the squashing grimp applies to an
external import; for TypeScript from the path tsc resolved. An import tsc cannot
resolve — usually a monorepo with no tsconfig `paths` mapping for its siblings — is
reported as unplaced rather than assumed public. See ADR 0013.

**`undeclared` applies here, unlike `[archkeep.externals]`.** A package missing from
`[archkeep.workspace.allowed]` fails the check: the set of workspace packages is
closed and every one of them was added on purpose, so a new one is exactly the kind
of decision ADR 0006 says an agent must not make quietly. This is the opposite of
`[archkeep.externals]`, where the universe of third-party packages is open and large
and a missing entry is deliberately left unconstrained.

**A package listed without its own rules file is unconstrained inside it.** Its
model is still built (the cross-package edges need it), but its own check does not
run at all — not even for cycles — so a workspace can be adopted one package's rules
file at a time.

```bash
archkeep check                       # every package's own check, plus the rules between them
archkeep check --format json         # {"workspace": ..., "ok": ..., "packages": [...], "between": {...}}
archkeep check --package core        # exactly like `archkeep check` inside core/ itself
archkeep graph                       # the workspace: packages as boxes, cross-package imports as edges
archkeep graph --package web         # drills into one package's own view
archkeep cycles                      # cycles between packages
```

`--update-baseline` at the root writes every configured package's own baseline plus
the workspace baseline, in one run. `metrics`, `why`, `deps` and `rdeps` do not read
`[archkeep.workspace]` at all; point them at a member's own directory
(`archkeep metrics core`), exactly as you would if it were not part of a workspace.
`graph` and `cycles`'s `--root` and `--hide-tests`, and `graph`'s `--externals`, need
a single package; at a workspace root they fail with a usage error naming `--package`
rather than silently doing nothing.

`archkeep init` never writes a `[archkeep.workspace]` table: which packages exist and
what may depend on what is the architectural decision a human is making, not one to
infer from imports. See ADR 0012.

## Rules inside a sub-package

The rules file names components, and a component is a direct child of the project
package. In `examples/shop`, that makes `orders` one component, and the checkout's steps
inside `orders/checkout/` cannot be told apart. Put an `archkeep.toml` in the
directory of the package whose children you want to constrain:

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

`archkeep init --root shop.orders.checkout` writes this file from the imports as they
are today, with `fail_on_cycles = false` and a comment naming the cycle it found. The
demo then deleted `"cart"` from `receipt`, the rule it breaks, and switched
`fail_on_cycles` on, so the cycle fails too. The root file is unchanged and still sees
the checkout as part of `orders`. In a real backend this replaced the 27 component
patterns issue #14 needed, and a false cycle through the parent package went with them.

`init --root` refuses `--config`, `--exclude`, `--language` and `--tsconfig` with
exit 2. Each one sets the root's rules or shapes the model, and a nested file has no
key to record it, so `check` would read a different model from the one `init`
inferred. `--externals` works, and writes the nested file's `[archkeep.externals]`.

How it works:

- `check` runs each nested file on the part of the model inside its package, and
  prints it as a section of its own with its own count of problems. The exit code is 1
  if the root or any scope fails.
- Names in `allowed`, `forbidden`, `layers`, `independent` and `ignored` are the short
  child names (`payment`). Module patterns in `components` and `exceptions` are read
  below the scope too, so `payment.*` in `shop/orders/checkout/archkeep.toml` means
  `shop.orders.checkout.payment.*`. A pattern that starts with the scope's own name is
  read in full, so `shop.orders.checkout.payment.*` still works. A pattern that matches
  no module says where it was read: `matches no module below shop.orders.checkout`.
- A scope's own `__init__.py`, when it imports or is imported, is a component named
  after the full scope id, `"shop.orders.checkout"` here. This is the way a project's
  root module is a component named after the project. Leave it out of `allowed` and
  `check` reports it as `undeclared`.
- A nested file holds rule keys only. `package`, `language`, `tsconfig`,
  `source_roots`, `exclude`, `type_checking_imports`, `public` and `workspace` belong to
  the root, and a nested file that sets one is a `ConfigError` that names the file and
  the key. The scope uses the root's `exclude` and `type_checking_imports`.
- A scope sees the imports between its own modules, and what they import from outside
  the project. Imports into the rest of the project are checked by the rules above it,
  so a `forbidden` entry that names a module there gets an `unknown_component` notice.
  To say which parts of a scope another package may reach, write it in the root file
  with qualified names: `plugin = ["core.ports", "core.types"]`.
- A `forbidden` rule with `indirect = true` follows chains through the whole project, so
  one that leaves the scope and comes back is found.
- The metrics of a nested file's components, and its `fail_on_zones`, count what imports
  them from the whole project and what they import in it, as the viewer does.
- An exception's pattern that matches no module below the scope is read in full. That is
  how to name a package outside the project (`openai`), or a step of a chain elsewhere in
  it (`shop.billing.invoice`).
- A nested file may hold a `baseline`, resolved against that file, or sit next to an
  `archkeep-baseline.json`. `check --update-baseline` writes one per scope.
- A nested file may contain further nested files. In a workspace, a member's scopes are
  reported inside that member's section. Run `init --root` against the member's
  directory, for example `archkeep init packages/core --root core.engine`, not the
  workspace root.
- A nested file in a package archkeep does not analyse (excluded, or not a package)
  gets an `unchecked_rules_file` notice instead of being ignored. So does a nested file
  in a workspace member that has no rules file of its own, because nothing checks inside
  that member. That notice is in the `between packages` section.
- `serve` draws a scope's failing imports as dashed orange lines when you drill into it
  and lists its problems in the check panel. `--watch` reloads when a nested file changes.

Not covered: limiting, in the nested file, which modules in the rest of the project
its components may import (the root file can, with qualified names), `archkeep metrics`
per scope (the numbers are in `check --format json`), and `[tool.archkeep]` in a nested
`pyproject.toml`.

### What a sub-package may import from outside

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

An import has to pass every file that covers it. The root's rules decide what
`acme_openai` may import as a whole, and its own file narrows that per child, so a
nested file can never allow what the root does not. With `acme_openai = []` in the
root's `[archkeep.externals]`, the `openai` import in `language.py` fails at the root
whatever the nested file says. `externals_undeclared`, the `partial_externals` notice,
the stdlib check and `[[archkeep.forbidden]]` with a package outside the project in
`to` work in a nested file as they do at the root, on the scope's children.
`archkeep init --root src.acme_openai --externals` writes the table from today's
imports.

A key that names part of a component in the root's `[archkeep.externals]`, such as
`"acme_openai.language"`, is a `ConfigError` that points here. See ADR 0021.

## Legacy code: baseline

```bash
archkeep check --update-baseline      # record today's failing problems in archkeep-baseline.json
archkeep check                        # known problems pass; new imports, new cycles and grown cycles fail
```

Commit the baseline. Once problems are fixed, the check warns that entries are
stale; run `--update-baseline` again so the baseline only shrinks.

## Looking at it

```bash
archkeep serve --watch                # browser viewer, redraws when files change
archkeep graph --mermaid              # paste into a PR description
archkeep metrics                      # Ca, Ce, I, A, D and zone per component
```

In the viewer:

- **Colour by** (the legend's buttons, or View → Colour by) colours boxes by their role
  in the current view, by instability or by zone, or not at all. The legend counts the
  boxes in each class; click a class to pick them out, and Esc to clear. Under
  Instability or Zone, a link opens a panel that plots the view's boxes and explains
  the numbers; [docs/metrics.md](metrics.md) is the longer version.
- **Drag a box** to move it. Graphviz routes the lines again when you let go. The
  layout is kept for that view in your browser, and **Reset layout** puts Graphviz's
  back. Nothing is written into the repo.
- **Scroll to pan**, with the wheel or two fingers. **Cmd or Ctrl and the wheel**, or a
  pinch, zooms around the pointer, and Cmd/Ctrl +, − and 0 zoom and fit (Ctrl off a
  Mac). To pan by dragging, drag the background, hold Space and drag anywhere, or drag
  with the middle button. **?** lists every shortcut.
- **The side panel** (source, details, rules, cycles) resizes from its left edge, and
  the browser keeps the width; double-click the edge for the default.
- **Red lines** are the imports that go against the flow. When boxes import each other in
  a circle, archkeep looks for an order that leaves few imports going up, and only those
  are red, or dashed orange when they also break a rule. The boxes of a cycle have red
  names.
- **Hidden lines.** A view of more than 30 lines hides each one that a longer chain of
  imports already makes. It always draws red lines, broken rules and what a plan changes.
  Point at a box to see all of its lines. The header says how many are hidden: click that,
  or View → Show every line, to draw them all.
- **The cycle count** at the top (or a cycle in the list below the diagram) opens a
  panel that breaks each cycle into its loops, shortest first, with the imports along
  each one. Hover a loop to light it up on the diagram, click to keep it lit, or
  **Highlight all**.
- **Line width** follows the number of imports. Hovering a box colours what it imports
  blue and what imports it violet, and shows its numbers in a card.
- **`/`** finds any package or module by name and opens the level that draws it.
- **Export → SVG or PNG** saves the view as you see it: your layout and colours, in
  light colours, with a legend. When lines are hidden, the picture says how many.
  **Mermaid and DOT** always list every line.

## Planning with an agent

Before an agent implements a feature that changes the architecture, it can show the
change on the real graph and wait for your OK. The plan is a TOML file outside the
repo, so two sessions on one repo never share one (ADR 0025):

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

## Asking it (agents and humans)

```bash
archkeep why domain infra             # the imports behind domain -> infra, or the shortest chain
archkeep deps services                # what services imports (--externals adds third-party packages)
archkeep rdeps services.pricing       # who imports it; also works for externals: rdeps requests
archkeep cycles [--root orders]       # every cycle at every level, as a path with its imports
```

Names can be full (`pkg.domain`) or relative to the package (`domain`), here and in
`graph --root`. Every query takes `--format json`, `--hide-tests` and `--runtime-only`,
which leaves out TYPE_CHECKING imports. `why` exits 1 when there is no dependency. See
ADR 0009.

`cycles` reads a level that has a rules file the way `check` does: the project level
by the root file's components, and a nested scope by its own. Such a cycle names the
file, as in `in shop (components from archkeep.toml): root -> services -> root`, and its
members are component names. Every other level is read as the package tree, with full
names. `--fold-root-modules` counts each package's own modules as one member named
after the package, at every level.

## Paragraph for the repo's CLAUDE.md / AGENTS.md

Every agent reads this file, whichever tool it runs in, so add the paragraph even when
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

## The hooks by hand

Without the plugin, this in `.claude/settings.json` runs the same check when the agent
stops. Use one or the other, or the check runs twice:

```json
{
  "hooks": {
    "Stop": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "command -v archkeep >/dev/null || exit 0; archkeep check --stop-hook"
          }
        ]
      }
    ]
  }
}
```

`--stop-hook` is what decides when to block, as [above](#claude-code-plugin). This version
checks the directory the agent is in, so it checks nothing once the agent has moved into
a directory without rules.

To have pre-commit run the archkeep you already installed instead of building its own:

```yaml
- repo: local
  hooks:
    - id: archkeep
      name: archkeep check
      entry: archkeep check
      language: system
      pass_filenames: false
      files: '\.(py|pyi|ts|tsx|mts|cts|js|jsx|mjs|cjs)$|archkeep\.toml$'
```
