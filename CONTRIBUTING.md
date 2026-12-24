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
npm ci                                     # once, for ESLint, tsc and the viewer's tests
```

## The checks a pull request has to pass

CI runs the same commands:

```bash
uv run ruff format --check && uv run ruff check   # formatting and lint
npm run lint:js                                   # ESLint on the viewer's JavaScript, zero warnings
npm run typecheck:js                              # tsc on the viewer's JavaScript, from its JSDoc, strict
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

A pull request that changes what the viewer shows has before and after screenshots in
its description, not in git.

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
