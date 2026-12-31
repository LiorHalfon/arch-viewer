---
name: architecture-rules
description: How to work in a repo that declares its dependency rules in archkeep.toml. Use when archkeep check fails, and before adding, moving or removing packages or modules, or the imports between them.
---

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

A plan file lists `[[component]]` entries with an `id`, and `[[import]]` and `[[remove]]`
entries with `from` and `to`. Ids are full, as `archkeep graph` prints them.

If `archkeep` is not installed, ask the human to run `uv tool install archkeep`. On
PyPI, the package named `archkeep` is a different project.
