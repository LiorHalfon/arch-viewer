# Rules reference

Most rules files need little more than this:

```toml
[archkeep]
package = "shop"

[archkeep.allowed]                    # component -> components it may import
api = ["domain", "billing"]
billing = ["domain"]
domain = []
```

This example has every key except the workspace table, which has [a page of its own](workspaces.md).
An unknown key is an error, with a suggestion.

```toml
[archkeep]
package = "shop"                     # default: the only package found
language = "python"                  # or "typescript"; default: discovered
# tsconfig = "server/tsconfig.json"  # TypeScript only; default: the one at the root
source_roots = ["src"]               # default: discovered
exclude = ["**/migrations/**"]       # file globs left out of everything
ignored = ["scripts"]                # components not checked
type_checking_imports = "include"    # default; "ignore" skips type-only imports
externals_undeclared = "error"       # default "allow"; see the next section
fail_on_violations = true
fail_on_cycles = true
baseline = "archkeep-baseline.json"  # this is the default, used when present

# The components other packages of a workspace may import. Does nothing outside one.
public = ["api", "domain"]

# No importing upwards. Peers in inner brackets may not import each other.
layers = ["api", ["billing", "shipping"], "domain"]
# These may not import each other.
independent = [["billing", "shipping"]]

# What each component may import. "all" means anything.
[archkeep.allowed]
api = ["domain", "billing", "shipping"]
domain = []

# Which packages outside the project each component may import.
[archkeep.externals]
llm = ["openai"]
ports = []                           # nothing outside the project

# Checked even when `allowed` says "all".
[[archkeep.forbidden]]
from = "domain"
to = "api"

# "from" also takes "*", every component. "to" may be a PyPI or npm package.
[[archkeep.forbidden]]
from = "*"
to = "openai"

# Fail too when domain reaches sqlalchemy through other code.
[[archkeep.forbidden]]
from = "domain"
to = "sqlalchemy"
indirect = true                      # default false

# Imports the rules let through, named by module. The reason is required.
[[archkeep.exceptions]]
importer = "shop.billing.legacy"
imported = "shop.api.schemas"
reason = "TT-123"

# The same, for type-only imports: a value import still fails.
[[archkeep.exceptions]]
importer = "shop.screens"
imported = "shop.api"
kind = "type_only"
reason = "a screen may name the shape of a prop it receives, never call the API"

# Optional: each component's one reason to change. Outside packages can have one too.
[archkeep.change_reason]
domain = "when the business changes its rules"
api = "when the HTTP API changes"
openai = "when the model vendor changes its API"

# Your own components, as dotted globs. A package pattern covers everything in it.
[archkeep.components]
adapters = ["shop.db", "shop.http_*"]

[archkeep.metrics]
threshold = 0.3                      # distance from the main sequence that is healthy
fail_on_zones = ["pain"]             # optional: fail when a component enters a zone
ignore = ["common"]                  # components fail_on_zones leaves alone
```

[Say why a rule matters](reasons.md), [choose what a rule names](components.md) and
[forbid indirect imports](indirect.md) have a page each.

## When a component is missing from a table

`allowed` and `externals` look alike, but a missing component means opposite things:

| Component missing from | What happens |
|---|---|
| `[archkeep.allowed]` | The check fails. A new top-level package is a human's decision, so an agent that adds one has to ask. |
| `[archkeep.externals]` | Nothing. The component may import anything outside the project. |

So `[archkeep.externals]` limits only the components you list in it. `check` helps with one
gap: when the table names a package for one component and an unlisted component imports it
too, you get a `partial_externals` notice, such as "`[archkeep.externals]` allows `openai`
for `llm`, but `checkout` also imports it and is unconstrained." Packages the table does not
name get no notice, so a repo with many dependencies is not flooded.

Once every component is listed, set `externals_undeclared = "error"`. A component that
imports anything outside the project and is not in the table then fails with
`undeclared_externals`. The default, `"allow"`, lets you add components one at a time. Any
other value is a `ConfigError`.

## Packages outside the project

`archkeep init --externals` writes `[archkeep.externals]` from today's imports, so you can
start from what is there and delete, as with `allowed`. A plain `archkeep init` leaves the
table out.

`[[archkeep.forbidden]]` can also name an outside package, with or without that table: a
PyPI or npm dependency, or a sibling package in a workspace
([ADR 0011](https://github.com/LiorHalfon/archkeep/blob/main/docs/decisions/0011-rules-for-outside-imports.md)). Two things are a `ConfigError`:

- **An outside package in `from`.** archkeep cannot see what a third-party package imports,
  so `from` is always a component or `"*"`.
- **A Python standard library module in `to`.** archkeep leaves those imports out of the
  graph, so the rule could never fail.

If a component of yours shares its name with a standard library module, `forbidden` means
your component: with `app/queue.py` in the project, `to = "queue"` and `to = "queue.worker"`
both work. `[archkeep.externals]` names only outside packages, so a standard library name is
refused there either way. Repos that set `language = "typescript"` or a `tsconfig` skip this
check, because npm has packages with names like `queue` and `string`.

## Type-only imports

A type-only import is one under `if TYPE_CHECKING:` in Python, or an `import type` in
TypeScript. archkeep checks it like any other, because you still need the other file to
understand this one. Set `type_checking_imports = "ignore"` to check runtime imports only.

To allow type-only imports between just two places, give an exception
`kind = "type_only"`. A value import between them still fails. Without `kind`, the exception
covers any import between the pair, and any other value is a `ConfigError`. It works the same
in `[[archkeep.workspace.exceptions]]`.

In a workspace, set `type_checking_imports` and `externals_undeclared` in each package's own
rules file. Either one in the root's `[archkeep]` table is a `ConfigError`.
