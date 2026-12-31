# Workspace mode

A `[archkeep.workspace]` table at the repo root checks and draws several packages as one
architecture. They can be Python, TypeScript or a mix. Each package keeps its own rules file
for what happens inside it, and the root says what may cross between them:

```toml
[archkeep.workspace]
packages = ["core", "plugins/openai", "server", "web"]   # paths relative to this file
fail_on_violations = true            # default true
fail_on_cycles = true                # cycles *between* packages; default true
baseline = "archkeep-baseline.json"  # optional, for the cross-package rules only

[archkeep.workspace.allowed]         # package -> packages it may import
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

`allowed`, `forbidden` and `exceptions` work as they do in a single package, with package
names in place of component names. `"all"` and `from = "*"` work too. `archkeep init` never
writes this table, because which packages may depend on which is for a human to decide
([ADR 0012](https://github.com/LiorHalfon/archkeep/blob/main/docs/decisions/0012-workspace-mode.md)).

- **A package missing from `[archkeep.workspace.allowed]` fails the check.** A new package is
  a decision an agent must not make quietly.
- **A package without its own rules file is not checked inside**, not even for cycles. You
  can adopt a workspace one package at a time.

## Commands in a workspace

```bash
archkeep check                    # every package's own check, plus the rules between them
archkeep check --format json      # keys: workspace, ok, packages, between
archkeep check --package core     # exactly like `archkeep check` inside core/ itself
archkeep check --update-baseline  # each package's baseline and the workspace's
archkeep graph                    # packages as boxes, imports between them as lines
archkeep graph --package web      # drills into one package's own view
archkeep cycles                   # cycles between packages
```

- `metrics`, `why`, `deps` and `rdeps` do not read the workspace table. Point them at one
  package's directory: `archkeep metrics core`.
- `--root` and `--hide-tests` (in `graph` and `cycles`) and `--externals` (in `graph`) need a
  single package, so at a workspace root they stop with an error that names `--package`.

## How archkeep recognises a sibling package

When one package imports another, archkeep matches the imported name against:

- for Python, the sibling's top-level module name
- for TypeScript, the `name` in its `package.json`, with or without the `@scope/` prefix
- for a TypeScript `../` import, the package whose directory holds the resolved file

A name that matches no sibling is an ordinary third-party dependency, and the importing
package's own `[archkeep.externals]` covers it.

Inside a package's own rules file, a sibling counts as an outside package too. So with
`externals_undeclared = "error"` there, the package has to declare the siblings it imports as
well as its third-party dependencies.

## What a package publishes

By default, a package that may import `core` may import any part of it. `core` can narrow
that in **its own** rules file:

```toml
# core/archkeep.toml
[archkeep]
package = "core"
public  = ["ports", "types"]   # component names, as in [archkeep.allowed]
```

Now `openai = ["core"]` at the root means core's `ports` and `types` only. Reaching anything
else is a `PRIVATE` problem that names the file, the line and what `core` does publish. A
sixth plugin needs no new rule, because the list lives with the package that owns it.

- **Without a `public` key, the whole package is public.** `public = []` publishes nothing.
- **The root may narrow it further** with a qualified name. `server = ["core.ports"]` allows
  core's ports and nothing else of `core`, as
  [inside a single package](components.md#naming-part-of-a-component).
- **The root may not widen it.** Naming a component that its owner does not publish is an
  error. For a deliberate one-off, use `[[archkeep.workspace.exceptions]]`, which requires a
  written reason.
- **Outside a workspace, `public` does nothing**, and `check` says so.

archkeep resolves the component an import reaches and never guesses it. When `tsc` cannot
resolve a TypeScript import, usually because the tsconfig has no `paths` for the siblings,
the import is reported as unplaced
([ADR 0013](https://github.com/LiorHalfon/archkeep/blob/main/docs/decisions/0013-public-surface.md)).

## Forbidding part of a package

A `[[archkeep.workspace.forbidden]]` rule may name a part on either side.
`to = "core.model"` fails only on imports that reach core's `model`, and
`from = "plugin.adapter"` only on imports made in plugin's `adapter`. Such an import is
reported once, as `FORBIDDEN`.

- A qualified name is a package, a dot and one of its components, the same names `public`
  uses. In TypeScript a component is a directory or file below the package's source root:
  `core.ports`, `core.index.ts`.
- A qualified name that does not exist, in `allowed` or `forbidden`, stops the check with
  exit 2. So does a rule with both ends in one package, such as `core.ports` to `core.model`.
  That one belongs in the package's own rules file
  ([ADR 0037](https://github.com/LiorHalfon/archkeep/blob/main/docs/decisions/0037-a-rule-inside-one-component-is-refused.md)).
- A plain name that is not a package gets an `unknown_component` notice.
