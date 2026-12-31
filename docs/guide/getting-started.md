# Get started

## Install it

```bash
uv tool install archkeep
cd ~/git/some-repo
archkeep .  # opens the viewer in your browser
```

- **Run it without installing:** `uvx archkeep check`, or `uvx archkeep@latest check` for the
  newest release.
- **Upgrade:** `uv tool upgrade archkeep`.
- **Stay on one minor version:** `uv tool install 'archkeep~=0.12.0'` is the newest 0.12.x.
- **Try what is not released yet:**
  `uv tool install git+https://github.com/LiorHalfon/archkeep`. Add `@latest` for the newest
  release, or `@v0.12` for the newest 0.12.x.
- **Work on archkeep itself:** `uv tool install --editable .` in a checkout puts `archkeep` on
  the PATH with your edits live.

## Adopt it

```bash
cd ~/git/some-repo
archkeep init   # writes archkeep.toml from today's imports
archkeep check  # passes straight away
```

1. Open `archkeep.toml` and **delete the dependencies that should not exist**. From then on
   the check fails until the code matches the design.
2. Say what makes each component change ([how](../rules/reasons.md)). `check` then
   tells whoever breaks a rule what the import would tie together.
3. If the code can't match the design yet, record today's problems in a
   [baseline](#legacy-code-baseline).

The exit code is `0` when the check passes, `1` when it finds problems and `2` when it could
not run.

To try rules without touching a repo, keep them elsewhere:

```bash
archkeep init <repo> --config /tmp/rules.toml
archkeep check <repo> --config /tmp/rules.toml
```

## Let an agent set it up with you

With the [Claude Code plugin](run-the-check.md#claude-code-plugin) installed, ask the agent to "set up
archkeep in this repo". Its skill `set-up-archkeep` takes the agent through the steps above
and stops for you in the middle:

1. It runs `archkeep init`, opens the viewer and reads the cycles.
2. It sends you one message: the dependencies it would forbid, with the line behind each, a
   draft of each component's reason to change, and where the check could run.
3. After you answer, it writes the rules, turns `fail_on_cycles` on, records today's
   problems in a [baseline](#legacy-code-baseline) and adds the check to your CI.

It does not fix the code. If you tell it not to ask anything, it forbids nothing and lists
what it doubts in its report.

## Legacy code: baseline

```bash
archkeep check --update-baseline  # writes archkeep-baseline.json
archkeep check                    # known problems pass, new ones fail
```

A new import that breaks a rule fails, and so does a new cycle or one that grew. Commit the
baseline. Once problems are fixed, the check warns that entries are
stale; run `--update-baseline` again so the baseline only shrinks.
