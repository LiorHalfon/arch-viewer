# Commands

| Command | What it does |
|---|---|
| `archkeep .` | Open the viewer (short for `archkeep serve .`) |
| `archkeep init` | Write `archkeep.toml` from today's imports |
| `archkeep check` | Check the code against the rules |
| `archkeep graph` | Print the current level as text, `--json`, `--dot` or `--mermaid` |
| `archkeep metrics` | Print Ca, Ce, instability, abstractness, distance and zone per component ([what they mean](../metrics.md)) |
| `archkeep why A B` | Show the imports behind A -> B, or the shortest chain |
| `archkeep deps X`, `archkeep rdeps X` | Show what X imports, or what imports X |
| `archkeep cycles` | List every cycle at every level, with its imports |

`archkeep check` exits 0 when the code follows the rules, 1 when it doesn't and 2 when it could
not run. `--format json` prints the report for scripts.

## Ask about the imports

```bash
archkeep why domain infra        # the imports behind it, or the shortest chain
archkeep deps services           # what services imports; --externals adds third-party
archkeep rdeps services.pricing  # who imports it; takes third-party packages too
archkeep cycles [--root orders]  # every cycle at every level, with its imports
```

- Names can be full (`pkg.domain`) or relative to the package (`domain`), here and in
  `graph --root`.
- Every query takes `--format json`, `--hide-tests` and `--runtime-only`, which leaves out
  `TYPE_CHECKING` imports.
- `why` exits 1 when there is no dependency ([ADR 0009](https://github.com/LiorHalfon/archkeep/blob/main/docs/decisions/0009-agent-queries.md)).

`cycles` uses your components at each level that has a rules file, as `check` does. Such a
cycle names the file: `in shop (components from archkeep.toml): root -> services -> root`.
Every other level is read as the package tree, with full names. `--fold-root-modules` counts
each package's own modules as one member named after the package, at every level
([why you may want that](../rules/components.md#modules-at-the-root-of-a-package)).
