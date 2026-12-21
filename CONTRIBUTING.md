# Contributing to archview

Thanks for trying archview. Issues and pull requests are welcome.

## Reporting a problem or an idea

Open an [issue](https://github.com/LiorHalfon/arch-viewer/issues/new/choose). The most
useful reports say which language and repo size you ran it on, the command, what you
expected and what you got. For a wrong dependency or a missing one, the output of
`archview why A B` helps most.

## Setting up

You need [uv](https://docs.astral.sh/uv/), and Node for the viewer's tests and for
TypeScript: 22.22+, 24.15+ or 26+.

```bash
git clone https://github.com/LiorHalfon/arch-viewer && cd arch-viewer
uv sync
npm ci --prefix tests/fixtures/ts-sample   # once, for the TypeScript tests
npm ci                                     # once, for ESLint and the viewer's tests
```

## The checks a pull request has to pass

CI runs the same commands:

```bash
uv run ruff format --check && uv run ruff check   # formatting and lint
npm run lint:js                                   # ESLint on the viewer's JavaScript, zero warnings
uv run mypy                                       # types
uv run pytest --cov                               # tests, coverage at least 95%
uv run scripts/crap.py                            # after the tests: no function over 8 CRAP
uv run archview check                             # archview's own architecture rules
```

CRAP is complexity and missing coverage in one number per function, in Python
([ADR 0038](docs/decisions/0038-no-function-scores-over-8-crap.md)) and in JavaScript
([ADR 0041](docs/decisions/0041-no-javascript-function-scores-over-8-crap.md)). When a
function is over 8, the check says whether to split it or to test it.

`node --test "tests/ui/**/*.test.mjs"` runs the viewer's JavaScript tests alone; pytest runs
them too. The `viewer-*` ones open the real page in jsdom (`tests/ui/page.mjs`).

## A change to the viewer

A pull request that changes what the viewer shows has two screenshots in its
description: one from before the change and one from after. That is most changes under
`src/archview/ui/`, and any other change that alters what the page draws. Take both of
the same view, at the same window size, with the same panel open or the same box
hovered, so the change is the only thing that differs.

Take the before shot from `main`, before you change the code or from a worktree of
`main`, and the after shot from your branch. `uv run archview serve examples/shop` opens
the shop in the viewer. Show another project when the shop cannot show the change.
Playwright, which `video/` installs, can take the screenshot from a script when the
change needs a click or a hover first.

The images go in the description, not in git. On GitHub, drag them into the
description. From the command line, gh 2.99 or later uploads them with `--attach`. Keep
the body and the images in one folder outside the repo, and refer to each image in the
body by its file name:

```bash
# /tmp/shots/body.md shows ![Before](before.png) and ![After](after.png)
gh pr create --title "..." --body-file /tmp/shots/body.md --attach /tmp/shots/before.png --attach /tmp/shots/after.png
gh pr edit 123 --body-file /tmp/shots/body.md --attach /tmp/shots/before.png --attach /tmp/shots/after.png   # one already open
```

gh uploads each file and puts its URL where the body names it. Uploading needs push
access to the repository, so from a fork, drag the images in on GitHub.

## How the code is organised

[AGENTS.md](AGENTS.md) is the short map: the layout under `src/archview/`, the decisions
already made and the conventions. Each decision that shaped the code has an ADR in
[docs/decisions](docs/decisions/). A change that alters one of them, or adds a
requirement in [docs/02-requirements.md](docs/02-requirements.md), records it there.

A few rules hold everywhere:

- archview never imports or runs the analysed code, and never uses the network.
- Output is deterministic: sort by name wherever there is a tie.
- Never edit `archview.toml` to make `archview check` pass. Fix the code, or explain in
  the pull request why the rule should change.
- Golden files change only on purpose: `UPDATE_GOLDEN=1 uv run pytest`, then read the diff.
