# 32. One step to run the check in another repo

Date: 2026-12-19

## Status

Accepted. Adds G5. The GitHub Action builds on the PyPI release of ADR 0029.

## Context

`archview check` helps only where nobody can skip it: CI, pre-commit, and the moment an
agent says it is done. Until now each of those meant copying YAML or JSON out of
`docs/06` and keeping the copy up to date. That is work between "interesting" and "it
runs in my repo", and most people stop there.

## Decision

This repository ships three ways in. Each is one step for the repo that wants it.

### A pre-commit hook

`.pre-commit-hooks.yaml` declares `id: archview`, so a user writes `repo`, `rev` and `id`.

- `language: python`, so pre-commit installs archview itself from the tag in `rev`.
- `pass_filenames: false`. One run reads the whole repo, since a rule is about the graph.
- It is filtered with `files` and not `types_or`: pre-commit has no type for `.mts` and
  `.cts`, so a commit that changed only those would skip the check. The pattern also takes
  the rules, the baseline, `tsconfig*.json`, `package.json` and `pyproject.toml`, because
  each can change the answer.

### A GitHub Action

`action.yml` at the root is a composite action, so a workflow needs a checkout and
`uses: LiorHalfon/arch-viewer@latest`.

- It runs the released package with `uvx`, in the version its own `pyproject.toml` names.
  One ref then pins both: `@v0.10.0` always gives the same result, and `@latest` moves.
  Running whatever is newest on PyPI would let a release change the result of a build
  pinned to an older tag.
- So **the floating tags move after PyPI has the version**. The Release workflow used to
  move `vX.Y` and `latest` first, and for those minutes, or for good if publishing
  failed, the action would have asked for a version that was not there.
- Two inputs. `path` is for one package of a monorepo, and `version` for another release.
- It installs uv only when the job has none, so it never swaps the uv a workflow chose.
  setup-uv is pinned to a commit, as some organisations require of nested actions too.
- It does not set up Node. A TypeScript repo has its own Node version, package manager and
  install step, and archview needs the result of all three.

### A Claude Code plugin

`.claude-plugin/marketplace.json` makes this repository a marketplace called
`arch-viewer`, with one plugin, `archview`, in `plugins/archview/`. It holds the Stop hook
and two skills.

- **The behaviour is `--stop-hook`'s**, unchanged: it blocks only a failing check, lets the
  agent stop the second time in a row, and never blocks when the check cannot run.
- **It looks for rules before it runs archview.** A plugin is usually on for every repo a
  person opens. Without this, each stop would read the code of repos that never adopted
  archview, and in TypeScript run their compiler.
- **It starts at the root of the repo.** The hook runs where the agent is, and an agent
  that ran `cd web` is in a directory without rules, where the check cannot run and so
  passes in silence. When the root has no rules, it uses the directory the agent is in.
- **It calls `arch-viewer`, not `archview`.** The other `archview` on PyPI (ADR 0029) also
  installs an `archview` command. It has no `check`, and its `argparse` exits 2 on a
  command it does not know, which is the code that blocks an agent.
- **The paragraph for `CLAUDE.md` is also the skill `architecture-rules`.** A plugin cannot
  add to a repo's `CLAUDE.md`. The agent always sees the skill's description, about 60
  tokens, and loads the rest when the check fails or before it changes the architecture.
  `docs/06` still recommends the paragraph itself, which every agent reads.
- **A second skill, `set-up-archview`, adopts archview in a repo.** Asked to set it up
  without the skill, three agents out of three ran `archview init`, said it was set up and
  stopped. Every import was still allowed and `fail_on_cycles` was off. The skill has the
  agent stop halfway and ask: which dependencies to forbid, each component's reason to
  change (ADR 0031) and where the check runs.
- **It is a skill of its own**, because the two disagree about `archview.toml`. During the
  setup the agent writes the rules the human chose. After it, the agent never edits them to
  make the check pass.
- **It sorts the components into business rules, details and wiring first**, and shows the
  human the groups. Told only which direction to forbid, agents recommended the wrong half of
  a cycle in 6 runs out of 12. With the groups, and the good direction kept off the list, 5
  out of 5 got it right. Wiring is a group because the rules need one place that may import
  everything. In a repo without it, an agent that added a feature later had nowhere to
  connect the API to the database.
- **It turns `fail_on_cycles` on before it records the baseline.** The baseline holds only
  what fails at that moment, so the other way round leaves a check that fails.
- **No `version`.** With one, users keep their copy until someone remembers to bump it.
  Without one they follow the commits, and `claude plugin validate` gives a warning.

## Approaches considered

- **`always_run: true` for pre-commit.** Simpler, but each commit to the docs would pay for
  a check that cannot have changed.
- **An action that installs from its own checkout.** It would need no PyPI and no change to
  the release order. But it builds from source on every run, and what it runs would not be
  the package everyone else installs.
- **The whole repository as the plugin.** Claude Code copies a plugin's directory into its
  cache, so every user would get the tests, the video and the docs.
- **A hook that runs `uvx arch-viewer`**, so that nothing needs installing. It would use the
  network when an agent stops, and a hook that fetches code should be asked for.

## Consequences

- None of the three works before the first release that contains it. `docs/06` and the
  README name `v0.10.0` as the pre-commit `rev`, so that release should follow the merge
  closely, under that number.
- Release tags have to stay annotated. `pre-commit autoupdate` looks at the tags that point
  at the release. With an annotated one it finds only `v0.10.1`, and with a lightweight one
  it would choose the floating `v0.10`, which then never moves for that user.
- pre-commit builds the hook with the Python it runs on itself. On 3.11 or older the
  install fails, and the user has to name a newer one with `language_version`.
- CI uses the action and the hook the way another repo would (the `one-step` job). It runs
  the latest release and not the version being built, which is not on PyPI yet.
  `tests/test_one_step_setup.py` runs the plugin's hook on the shop, and the action's steps
  with a stand-in for `uvx`. It parses each command the skills name, and follows the setup
  skill's rules step on the shop. What an agent makes of a skill has no test: after a
  change to one, try it on a sample repo.
- Listing the plugin in a directory, or the action in GitHub's Marketplace, is a separate
  decision.
