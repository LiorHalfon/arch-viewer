# 28. ESLint for the viewer's JavaScript

Date: 2026-12-13

## Status

Accepted. Amended by ADR 0041: the root `package.json` also installs jsdom, for the viewer's
tests. Amended by ADR 0043: it also installs TypeScript, which checks the viewer's JavaScript
from its JSDoc, and no comment may switch that check off either.

## Context

ruff and mypy hold the Python to a standard on every push. The viewer's JavaScript, about
thirty plain ES modules with no build step (ADR 0017, ADR 0027), had only its Node
tests: an undefined name, an unused import or an unreachable branch went unnoticed until
a browser hit it. Splitting `app.js` into modules made that likelier, since every module
now imports names from others.

## Decision

- **ESLint with `@eslint/js` recommended**, in a flat `eslint.config.js` at the root.
  Browser globals for `src/archview/ui/`, plus the two that `index.html` loads from
  `vendor/` before the modules (`Viz`, `hljs`). Node globals for `tests/ui/`, for the
  TypeScript reader `src/archview/extract/*.mjs` and for the config itself.
  `src/archview/ui/vendor/` (third-party, minified), `tests/fixtures/` (code archview
  analyses, not its own), `.claude/` (worktrees of this repo), `.venv/`, `_site/` and
  `dist/` are ignored.
- **No rule is turned off, and comments cannot turn one off.** `noInlineConfig` makes
  ESLint ignore `eslint-disable` comments, and unused ones are errors. A finding is fixed
  in the code. A rule may be turned off only in the config, with a one-line reason
  beside it; none is today.
- **Zero warnings**: `npm run lint:js` runs `eslint --max-warnings 0 .`, and CI's "Lint
  JavaScript" step runs it on every push and pull request.
- **Pinned in a root `package.json` with a lockfile**, not `npx --yes eslint@<version>`.
  The flat config imports `@eslint/js` and `globals`, and Node resolves a config's
  imports from the config's own folder, so a one-off `npx` of ESLint alone cannot load
  it; `npx -p` for three packages still would not put them where the config looks. The
  root `package.json` is private, lists the three exact versions as dev dependencies,
  and `npm ci` installs exactly what `package-lock.json` says. archview is still a Python
  package: nothing reads this `package.json` at run time, and archview decides a repo's
  language from `tsconfig.json`, which this repo has none of.
- **`"type": "module"`** in that `package.json`, so Node and ESLint read `.js` files as
  the ES modules they are, without guessing. The vendored bundles are UMD scripts whose
  Graphviz runtime calls `require` under Node, so `src/archview/ui/vendor/package.json`
  marks that folder `"type": "commonjs"`, and the Node tests load Graphviz as before.

## Consequences

- Contributors run `npm ci` once at the root, as they already do for the TypeScript
  fixture, and `npm run lint:js` before a pull request (CONTRIBUTING.md, AGENTS.md).
- The first run found four problems, all fixed in the code: `hljs` used as an undeclared
  global in `panel.js` (it is now declared with `Viz`) and a test that assigned to a
  bare `window` where it meant `globalThis.window`.
- A version bump is a deliberate change to `package.json` and the lockfile, the three
  together: `@eslint/js` follows `eslint`'s major version.
- `vendor/package.json` ships with the wheel and is served next to the bundles. It
  changes nothing in a browser, which reads the scripts as classic scripts either way.
