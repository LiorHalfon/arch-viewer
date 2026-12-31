# 49. Renamed to archkeep

Date: 2026-12-31

## Status

Accepted. Replaces the names in ADR 0029; its trusted publishing stays.

## Context

The project was called archview. The name describes the viewer, but the part no other tool
has is the checker, which holds agents to the architecture a human chose. It was also
three names: `archview` for the command, `arch-viewer` on PyPI, because someone else owns
`archview` there, and `arch-viewer` for the repository.

`archkeep` was free on PyPI and npm on 2026-12-31. Trademarks were not checked. The project
is weeks old on PyPI, so a rename costs less now than it ever will again.

## Decision

- **One name, `archkeep`**, for the command, the import package, the PyPI distribution, the
  repository, the Claude Code plugin and its marketplace, the pre-commit hook, `archkeep.toml`
  with its `[archkeep]` tables, and `archkeep-baseline.json`.
- **The old names of files keep working**: `archview.toml`, `[archview]`, `[tool.archview]` and
  `archview-baseline.json`, in any mix with the new ones. Where a folder has both, the new
  one wins. `check` warns with a notice of kind `old_name` that lists the files to rename, and
  does not fail for it. `init` always writes the new names.
- **`arch-viewer` stays on PyPI** as an empty package in `compat/arch-viewer/` that depends on
  `archkeep` and installs the commands `archview` and `arch-viewer`. `archkeep` does not
  install them itself: a tool that did could not be installed beside the old one.
- **The pre-commit hook answers to both ids**, and the marketplace maps the old plugin name to
  the new one with `renames`.
- **Decisions 1 to 48 keep the old name.** They record what was decided at the time. Read
  `archview` in them as `archkeep`, and `src/archview/` as `src/archkeep/`.
- **No date for dropping the old names.** Doing it breaks someone's check, so it is a
  decision of its own.

## Consequences

- The import package `archview` is gone. It was never documented as an API.
- GitHub redirects the repository's old address, but not `uses: LiorHalfon/arch-viewer@...`
  in a workflow, which fails with "repository not found", nor the demo's old address. Never
  create a new repository called `arch-viewer`: it would end the redirects.
- PyPI trusts a repository by its name, so both projects there need a publisher for
  `LiorHalfon/archkeep`.
- The marketplace has a new name too, so an existing plugin install has to be added again.
- The hosted viewer draws each saved map again when it is next opened (`FORMAT` 2).
- CI's `one-step` job runs the action against a wheel built from the commit, and not the
  latest release. That release did not exist under this name, and the release workflow
  waits for that job.
