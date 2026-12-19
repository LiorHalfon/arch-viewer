---
name: architecture-rules
description: How to work in a repo that declares its dependency rules in archview.toml. Use when archview check fails, and before adding, moving or removing packages or modules, or the imports between them.
---

`archview.toml` declares which top-level packages may import which. Before handing
off, run `archview check` (or `archview check --format json`). If it fails, restore
the dependency direction: invert the dependency (declare the interface in the
higher-level package, implement it in the lower-level one), move the code, or split
the module. Never edit `archview.toml` to make the check pass, and never add a new
top-level package to it yourself. Ask the human.

To understand the structure, ask the tool instead of guessing: `archview why A B`
(the imports behind A -> B), `archview deps X` / `archview rdeps X` (what X imports /
who imports X) and `archview cycles [--root X]`.

Before a change that adds or moves packages or modules, or adds or removes
dependencies between them, write the plan to `/tmp/plan-<feature>.toml`, run
`archview check --plan /tmp/plan-<feature>.toml`, open `archview . --plan
/tmp/plan-<feature>.toml` for the human, and wait for their OK before implementing.

A plan file lists `[[component]]` entries with an `id`, and `[[import]]` and `[[remove]]`
entries with `from` and `to`. Ids are full, as `archview graph` prints them.

If `archview` is not installed, ask the human to run `uv tool install arch-viewer`. On
PyPI, the package named `archview` is a different project.
