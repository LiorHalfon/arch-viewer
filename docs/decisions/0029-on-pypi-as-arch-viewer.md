# 29. On PyPI as arch-viewer

Date: 2026-12-13

## Status

Accepted. Settles open decision 4 in `docs/02-requirements.md`.

## Context

archview installs from GitHub today (`uv tool install git+https://...@latest`), which
works but is long, needs git, and is not what anyone types first. PyPI is where
`uv tool install`, `uvx` and `pip` look.

The name `archview` is taken on PyPI by another project, an architecture viewer for
Python by a different author (0.2.7 when checked). `arch-viewer` was free, and so were
its spellings `arch_viewer` and `archviewer`. It is also this repository's name.

## Decision

- **The distribution is `arch-viewer`** (`name` in `pyproject.toml`). The import package
  stays `archview` and the command stays `archview`, so nothing that imports, configures
  or scripts archview changes: `archview.toml`, `[tool.archview]`, `archview check` in CI
  and hooks.
- **A second command, `arch-viewer`**, runs the same `archview.cli:main`, so the
  one-line run needs no `--from`: `uvx arch-viewer .`. Its usage line still says
  `archview`.
- **Install lines name PyPI**: `uv tool install arch-viewer` and `uvx arch-viewer .`.
  The GitHub line stays, for the latest from main before a release.
- **Never `uvx archview` or `pip install archview`** in docs or messages: those fetch the
  other project.
- **Published by the Release workflow with trusted publishing.** After the GitHub
  release, a `pypi` job builds the tag with `uv build` and uploads it with
  `pypa/gh-action-pypi-publish` (pinned to v1.14.3), in the `pypi` environment with
  `id-token: write`. PyPI trusts that workflow and environment, so no API token exists
  to leak or rotate. `skip-existing` lets a rerun of the same tag succeed.
- **The git tags stay.** The workflow still moves `vX.Y` and `latest`, so git installs
  that pin them keep working.

## Consequences

- One-time setup, by the owner: a PyPI account, a pending trusted publisher for
  `arch-viewer` (owner `LiorHalfon`, repo `arch-viewer`, workflow `release.yml`,
  environment `pypi`), and a `pypi` environment in the repository's settings. Until then
  the `pypi` job fails and the GitHub release still happens.
- The PyPI badge shows "not found" until the first release is published.
- Someone who installed archview from GitHub has a uv tool called `archview` that owns
  the `archview` command; installing `arch-viewer` beside it clashes on that command.
  They run `uv tool uninstall archview` first, as `docs/06` says.
- The README's GIF uses an absolute URL so the PyPI page shows it, and the sdist leaves
  `docs/images/` out (3.5 MB down to 0.9 MB). The README's other links are relative to
  the repository and only work on GitHub. Since 2026-12-19 the URL points at the `media`
  branch; `docs/images/demo.gif` stays for the pages published before that (ADR 0024).
- Built files are named `arch_viewer-X.Y.Z-py3-none-any.whl` and
  `arch_viewer-X.Y.Z.tar.gz`.
