# Run the check

Agents sometimes break the architecture, and so do people, so run the check where nobody can
skip it. There are three places, and each takes one step. All of them need
[rules in the repo](getting-started.md#adopt-it) first.

## GitHub Actions

Add one line after the checkout:

```yaml
# .github/workflows/archkeep.yml
name: archkeep
on: [push, pull_request]
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: LiorHalfon/archkeep@latest
```

TypeScript needs Node and the repo's own packages, so install them between the two:

```yaml
      - uses: actions/setup-node@v7
        with:
          node-version: 24
      - run: npm ci
```

- The ref picks the version of archkeep too. `@latest` is the newest release, `@v0.12` the
  newest 0.12.x, and `@v0.12.0` is always that one. Pin one if a new release should not be
  able to change the result of a build.
- `path` checks another directory, such as one package of a monorepo, and `version` runs
  another release:

  ```yaml
      - uses: LiorHalfon/archkeep@latest
        with:
          path: packages/core
          version: 0.12.0
  ```

## pre-commit

In `.pre-commit-config.yaml`:

```yaml
repos:
  - repo: https://github.com/LiorHalfon/archkeep
    rev: v0.12.0
    hooks:
      - id: archkeep
```

- `pre-commit autoupdate` moves `rev` to the newest release. Don't write `latest` there:
  pre-commit keeps the first copy it fetches of a `rev`, so it would never move.
- It runs when Python, TypeScript or JavaScript files changed, or the rules, a
  `tsconfig.json`, a `package.json` or `pyproject.toml`, and it always checks the whole
  repo. Other commits skip it.
- archkeep needs Python 3.12 or newer, and pre-commit builds the hook with the Python it
  runs on itself. If that one is older, the install fails with `requires a different
  Python`. Name a newer one under `id`: `language_version: python3.12`.
- For another directory, add `args: [packages/core]` under `id`.
- TypeScript needs Node on the PATH and the repo's `npm install`, as everywhere.

## Claude Code plugin

With `archkeep` installed ([how](getting-started.md#install-it)), in a Claude Code session:

```
/plugin install archkeep --marketplace LiorHalfon/archkeep
```

or from a shell:

```bash
claude plugin install archkeep --marketplace LiorHalfon/archkeep
```

The plugin runs the check each time the agent stops, and hands a failure back to it with
the file, the line and a way to fix it.

- It blocks the stop only when the check fails, and lets the agent stop the second time
  in a row, so a problem that needs a human cannot trap it.
- It never blocks when the check cannot run, such as on a broken rules file.
- It does nothing when archkeep is not installed, or in a repo without rules, so it is
  safe to have on everywhere.
- It checks the root of the repo, even when the agent has changed directory. When the
  root has no rules, it checks the directory the agent is in.
- It brings two skills. `set-up-archkeep` adopts archkeep in a repo
  [with you](getting-started.md#let-an-agent-set-it-up-with-you). `architecture-rules` is
  [this paragraph](agents.md#add-a-paragraph-to-claudemd-or-agentsmd), which the agent loads when the
  check fails or before it changes the architecture.

To turn it on for everyone who works in a repo, run these two there and commit the
`.claude/settings.json` they write. Each person then runs the second one once:

```bash
claude plugin marketplace add LiorHalfon/archkeep --scope project
```

```bash
claude plugin install archkeep@archkeep --scope project
```

On Claude Code older than 2.1.292, which has no `--marketplace`, use the same two commands
without `--scope project`.

## The hooks by hand

Without the plugin, this in `.claude/settings.json` runs the same check when the agent
stops. Use one or the other, or the check runs twice:

```json
{
  "hooks": {
    "Stop": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "command -v archkeep >/dev/null || exit 0; archkeep check --stop-hook"
          }
        ]
      }
    ]
  }
}
```

`--stop-hook` is what decides when to block, as [the plugin does](#claude-code-plugin). This version
checks the directory the agent is in, so it checks nothing once the agent has moved into
a directory without rules.

To have pre-commit run the archkeep you already installed instead of building its own:

```yaml
- repo: local
  hooks:
    - id: archkeep
      name: archkeep check
      entry: archkeep check
      language: system
      pass_filenames: false
      files: '\.(py|pyi|ts|tsx|mts|cts|js|jsx|mjs|cjs)$|archkeep\.toml$'
```
