# Stop hook: check the repo's dependency rules and hand a failure back to the agent
# (ADR 0036). `--stop-hook` reads the hook's input from stdin and decides: it blocks only
# a failing check, and not twice in a row.

# Not `archview`: another package on PyPI installs a command of that name (ADR 0029).
command -v arch-viewer >/dev/null 2>&1 || exit 0

has_rules() {
  [ -f "$1/archview.toml" ] || grep -qs '^\[tool\.archview' "$1/pyproject.toml"
}

# The repo's root first, because the agent may have changed directory. A repo without
# rules stops here, before anything reads its code.
for dir in "$(git rev-parse --show-toplevel 2>/dev/null)" .; do
  if [ -n "$dir" ] && has_rules "$dir"; then
    exec arch-viewer check "$dir" --stop-hook
  fi
done
exit 0
