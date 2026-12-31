# Moving from archview

archkeep was called archview, and `arch-viewer` on PyPI, before 0.12.0 ([ADR 0049](https://github.com/LiorHalfon/archkeep/blob/main/docs/decisions/0049-renamed-to-archkeep.md)). Your rules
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
   [install it again](run-the-check.md#claude-code-plugin).
6. Change the commands in the repo's `CLAUDE.md` or `AGENTS.md` from `archview` to `archkeep`.
