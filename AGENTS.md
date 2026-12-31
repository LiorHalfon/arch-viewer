# archkeep

An architecture viewer and dependency-rules checker for Python and TypeScript code
bases, inspired by Uncle Bob's arch-view and dependency-checker (Clojure). Two faces,
one model: an interactive drill-down diagram of packages and modules with dependency
direction and cycles, and a deterministic `check` command that holds AI coding agents to
a declared dependency structure.

## State of the repo

`src/archkeep/` holds:

- `extract/` reads the imports: grimp plus an `ast` pass for Python, the TypeScript
  compiler API for TypeScript (ADR 0010). A path inside a package opens that package, and
  a file that cannot be read is left out and named (0034). `definitions.py` says which
  definitions count towards abstractness: not data, not exceptions (0048).
- `model/` builds views, cycles, layers along a tangle's main direction (ADR 0040), metrics
  and the agent queries (ADRs 0008, 0009), and applies a plan of components and imports not
  built yet (ADR 0025).
- `rules/` is the checker (ADR 0006), with layers, zones and a baseline. Its own
  `archkeep.toml` says what each module is for and may import (0039). Rules can name a
  package outside the project (0011) and reach test code, exceptions can cover type-only
  imports (0015), rules files can sit inside sub-packages (0016, 0021), and a rule can
  name part of a component (0018, 0020) or follow indirect imports (0035). `check` says
  what it is not checking (0014), and each component's one reason to change explains a
  broken rule (0031).
- `workspace.py` checks and draws several packages as one architecture, each with its
  public surface (ADRs 0012, 0013).
- `server/` and `ui/` are the viewer. The UI draws its own SVG from Graphviz's layout,
  with colour schemes, dragging and quick find (ADRs 0007, 0017), and hides the implied
  lines of a big view (0040); `ui/app.js` wires one module per part of the page (ADR 0027),
  and the modules in `ui/html-builders/` make what they say (0041). `server/snapshot.py`
  bakes it into the static site of the public demo (ADR 0022).
- `render/` writes DOT, Mermaid and the check report.
- `cli.py` has `graph`, `check`, `init`, `metrics`, `serve`, `why`, `deps`, `rdeps` and
  `cycles`. Every command reads components the way `check` does (ADR 0019).

`hosted/` is a separate service that draws any public Python repo from its GitHub address
(`archkeep_hosted`, ADR 0042). It depends on archkeep, never the other way round.

Other repos add the check in one step (ADR 0036): `.pre-commit-hooks.yaml`, the GitHub
Action in `action.yml`, and the Claude Code plugin in `plugins/archkeep/`, listed by
`.claude-plugin/marketplace.json`.

The repo commits its own `archkeep.toml`. `tests/test_self_check.py` enforces it, and
GitHub Actions (`.github/workflows/ci.yml`) runs tests, lint and `archkeep check` on
every push. `examples/shop` is the demo the README's video is made from (ADR 0030);
`tests/test_examples.py` pins its roles, its one cycle and its one broken rule.

Read in this order:

1. `docs/02-requirements.md`: what to build (the IDs A*/V*/C*/G*/N* are referenced everywhere)
2. `docs/05-architecture.md`: the architecture, the formats and the risks
3. `docs/decisions/`: one ADR per decision that shaped the code; the file names say which
4. `docs/03-reference-uncle-bob-tools.md`: the original design (arch-view, dependency-checker)
5. `docs/04-research-tool-landscape.md`: what exists; why grimp, why not X
6. `docs/guide/` and `docs/rules/`: how to use archkeep, one short page per subject. They are
   the docs site, with `docs/index.md`, `docs/metrics.md` and `docs/comparison.md` (ADR 0052)
7. `docs/metrics.md`: Ca, Ce, I, A, D and the zones
8. `docs/01-video-notes.md`: the talk that started this

## Decisions already made

- Python and TypeScript (ADR 0010); the model JSON and everything above the extractors stay language-agnostic.
- Scope = viewer **and** checker, sharing one analysis core.
- Extraction via **grimp** (BSD-2). Do not write a custom import resolver.
- Rules file: `archkeep.toml` with an `allowed` map per component (dependency-checker style); `archkeep init` infers it.
- Viewer: local web UI, plain ES modules, no build step (weighed again in ADR 0043). Graphviz-WASM (`@viz-js/viz`) lays every view out and the UI draws the SVG from its JSON (ADR 0017); ELK + React Flow only if interactions demand more.
- Static analysis only: never import or execute the analysed project's sources, though reading TypeScript does run that repo's own `typescript` compiler. No network. Permissive licences only.
- `archkeep` is the one name, on PyPI too. It was `archview` (`arch-viewer` on PyPI) before
  0.12.0; the old file names still work, and older ADRs keep the old name (ADR 0049).

## Conventions

- Python 3.12+, `uv` for envs/locking, `pytest`, `ruff` (format + lint), type hints in modern style (`str | None`).
- The viewer's JavaScript: plain ES modules, ESLint's recommended rules with no `eslint-disable` comments (ADR 0028),
  and type-checked by tsc from JSDoc against the server's types in `ui/types.d.ts`, with no `@ts-ignore` (ADR 0043),
  in strict mode with no `any` (ADR 0044).
- Layout: `src/archkeep/{extract,model,rules,render,server,ui,cli.py}`; `tests/` with fixture projects under `tests/fixtures/` and golden JSON outputs.
- No function over 8 CRAP, in Python or JavaScript, and no exception without a reason
  (ADRs 0038, 0041). The viewer's page modules are tested on the real page, in jsdom.
- Small functions, tests first for the core, deterministic output (sort by name wherever there is a tie).
- The repo commits its own `archkeep.toml`; `archkeep check` must pass on this code base (CI).
- Keep this file short; put details in `docs/`.

## Working agreements for sessions

- Work in vertical slices (extract → model → CLI → UI), one feature at a time. Dogfood on `examples/shop` and on any real repo you have.
- Never edit a rules file to make `archkeep check` pass; fix the code or ask.
- A viewer change that needs a new field in the hosted viewer's saved answers must raise `FORMAT` in `hosted/src/archkeep_hosted/store.py`, or saved maps break.
- A new page of the docs site goes in the `nav` of `zensical.toml`. From those pages, link to files outside
  the site, such as ADRs, by their full GitHub address.
- Update `docs/02-requirements.md` when a requirement changes; record decisions in `docs/decisions/` (ADR style, one file each). Specs and plans are working notes in `docs/superpowers/`, which git ignores.
- A pull request that changes what the viewer shows has before and after screenshots in its description, not in git.
- The README's video is made in code in `video/` (ADR 0024). When a change alters what it shows (the shop's views, how the viewer draws them, the check's output), run `npm run assets` in `video/` and commit `src/generated/archkeep.ts`; CI fails until you do. The same command captures the real viewer for the video's longest scene, so a change to the viewer's page can move what its mouse points at: look at the stills. The README's GIF is on the `media` branch, so `main`'s history does not grow with it. When the change is visible in the video and is on `main`, run `npm run render`, look at `video/out/demo.gif`, then `npm run publish-gif`; the README shows it within minutes. Never replace or delete `docs/images/demo.gif`: the README pages already on PyPI link to it.

## Useful commands

`archkeep` is installed as an editable uv tool (`uv tool install --editable . --force`
after dependency changes), so code edits here are live everywhere.

```
uv run archkeep graph                              # this repo, as text
uv run archkeep graph examples/shop [--json|--dot]
uv run archkeep graph examples/shop --root shop.orders   # drill down
archkeep .                                        # in any repo: the viewer (short for `archkeep serve .`)
uv run archkeep serve examples/shop --watch       # viewer in the browser
uv run archkeep graph --mermaid | --externals | --hide-tests
uv run archkeep metrics                           # Ca, Ce, I, A, D, zone per component
uv run archkeep check [--format json] [--update-baseline]   # exit 0 pass, 1 problems, 2 could not run
uv run archkeep check examples/shop               # exit 1: the demo's planted cycle and broken rule
uv run archkeep serve examples/shop --plan examples/shop/plan.example.toml  # a plan (ADR 0025)
(cd hosted && uv run archkeep-hosted)             # the hosted viewer, on localhost (ADR 0042)
bash hosted/scripts/check_image.sh                 # build the hosted image and check it answers
uv run archkeep why cli networkx                   # also: deps X, rdeps X, cycles [--root X]
uv run archkeep init <repo> --config /tmp/rules.toml   # rules kept outside that repo
uv run archkeep graph tests/fixtures/ts-sample     # TypeScript (needs node + npm ci there)
uv run archkeep check --package core               # at a workspace root: check one member alone
uv run archkeep graph --package core               # ditto for the view; drop --package for the whole workspace
npm ci --prefix tests/fixtures/ts-sample           # once, for the TypeScript tests
uv run pytest && uv run ruff check
uv run pytest --cov && uv run scripts/crap.py     # CRAP per function, at most 8
npm ci                                             # once, for the three below
node --test "tests/ui/**/*.test.mjs"              # the viewer's JS tests alone (pytest runs them too)
npm run lint:js                                    # ESLint on the viewer's JS, zero warnings (ADR 0028)
npm run typecheck:js                               # tsc on the viewer's JS, strict, builds nothing (ADRs 0043, 0044)
UPDATE_GOLDEN=1 uv run pytest                      # accept new golden files, then read the diff
(cd video && npm run render)                       # render the video and the README's GIF into video/out/
(cd video && npm run publish-gif -- --dry-run)     # show what publishing that GIF would push; drop --dry-run to publish
uv run scripts/build_pages.py _site                # the public demo as a static site (ADR 0022)
uv run --group docs zensical serve                 # the docs site, on localhost (ADR 0052)
uv run --group docs zensical build --strict        # fails on a broken link between its pages
```

Releasing: bump `version` in `pyproject.toml`, run `uv lock` in `hosted/` (its `uv.lock`
records archkeep's version and dependencies, and the hosted CI job's `uv sync --locked`
fails without it; run it after any change to the root's dependencies too, not only a bump),
commit both, wait for CI, then
`git tag -a vX.Y.Z -m "..." && git push origin vX.Y.Z`. The Release workflow checks that
the tag matches the version, reruns CI, builds, creates the GitHub release, publishes the
same tag to PyPI as `archkeep` with trusted publishing (ADR 0029; no token), then moves
the floating `vX.Y` and `latest` tags to it, for `uses: LiorHalfon/archkeep@latest`
(ADR 0036). Keep the release tag annotated (`-a`): `pre-commit autoupdate` would pick
`vX.Y` over a lightweight one. The README's install line,
`uv tool install archkeep`, never names a version. Minor bump per feature or breaking change (rules file, JSON,
flags, exit codes), patch for fixes; no release for docs, tests or CI.
