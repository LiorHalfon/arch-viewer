# 43. The viewer's JavaScript is type-checked, and still not built

Date: 2026-12-21

## Status

Accepted. Keeps ADR 0007's rule that the viewer has no build step, after weighing one again.
Amends ADR 0028: the root `package.json` also installs TypeScript.

## Context

The viewer is 39 plain ES modules, about 4,000 lines (ADRs 0027, 0041). What the server sends
it, the view, the tree, a file's source, the check report, is the contract between the Python
and the page. A field renamed on the Python side failed only when a page test or a person
reached the code that read it.

TypeScript would check that. A browser does not run `.ts` files, though, so writing the
viewer in TypeScript means a build step, and ADR 0007 ruled one out. It was weighed again.

What a build step would give:

- TypeScript's own syntax, in place of types in JSDoc comments.
- The vendored Graphviz and highlight.js from npm, pinned by the lockfile, instead of copied
  into `ui/vendor/` by hand.
- Room for a framework such as React or Svelte.

What it would cost:

- **Where the built file lives.** The wheel ships `src/archview/ui/` as it is, and the
  server serves those files. pre-commit installs archview from the git clone
  (`language: python` in `.pre-commit-hooks.yaml`), so hatchling builds it on the user's
  machine. A build hook would need Node there, or skip and leave that install with no
  viewer. The other way is to commit the built file. Then every viewer pull request also
  changes a generated bundle, and two viewer branches always conflict in it.
- **Tests and the browser run different code.** The Node tests and the CRAP score read the
  source; the browser would run the bundle.
- **A watcher in the dev loop.** Today an edit shows on the next reload, in every worktree.

The pre-commit cost goes away if the hook moves to a repo of its own that installs the wheel
from PyPI. That would change every adopter's `.pre-commit-config.yaml`. Node 24 runs
TypeScript whose types it can erase, so the tests could keep reading the source. Neither
changed the answer. Types without the syntax come from JSDoc, as below. The two vendored
libraries could come from npm through a script that copies them, with no build. And most of
the viewer is the SVG drawing (ADR 0017), which a framework would wrap, not replace.

## Decision

- **tsc checks the JavaScript from its JSDoc and builds nothing.** `jsconfig.json` turns on
  `checkJs` and `noEmit` for `src/archview/ui/` and the check below. It is a
  `jsconfig.json` and not a `tsconfig.json` because archview reads a repo with a
  `tsconfig.json` at its root as TypeScript, and this repo is Python.
- **TypeScript 7.1.2**, pinned in the root `package.json` like ESLint. `npm run
  typecheck:js` runs it, CI runs it in its own step, and `tests/test_ui_js.py` runs it under
  pytest, as it does the Node tests.
- **`ui/types.d.ts` says what the server sends.** Each shape names the Python that builds
  it: `ProjectSummary`, `View` with its `ViewNode`s and `ViewEdge`s, `Tree`, `Source`,
  `Report`, `WorkspaceReport` and the rest. It also declares the part of Graphviz and
  highlight.js the viewer uses. No page loads it.
- **tsc checks the server's real answers against those types.** `tests/ui/payloads.check.js`
  assigns the golden answers for `examples/shop` to them. pytest keeps that golden file equal
  to what the server says, so a field renamed in Python fails the type check until
  `types.d.ts` says the same, and then every read of the old name that tsc can see fails too.
- **The parameters that carry the server's data have types**, 146 of them, given by name
  (`view`, `node`, `edges`, ...) and corrected where tsc showed that a name held something
  else. Renaming a field in `types.d.ts` finds 4 of 4 reads of `has_children`, 14 of 14 of
  `zone` and 17 of 19 of `violation`.
- **`$$(selector, root)`** in `state.js` finds elements typed as HTML elements, because tsc
  cannot read a selector. Elsewhere a cast says which element the code expects, such as
  `/** @type {HTMLInputElement} */ ($("opt-tests"))`: 48 of them.
- **Not strict yet.** With `strict` on, tsc reports 1,392 findings: 849 parameters with no
  type and 224 values that may be null. Turning it on is its own piece of work, done in
  ADR 0044.
- **No comment switches the check off.** `@ts-ignore`, `@ts-expect-error` and `@ts-nocheck`
  fail a test, as `eslint-disable` comments do under ADR 0028. A finding is fixed in the code
  or in the types.

## Rejected approaches

- **A build step,** for the reasons above.
- **A `tsconfig.json`,** which would make `archview check` read this repo as TypeScript.
- **Types in `@typedef` comments inside a `.js` file.** The shapes are long, and a `.d.ts`
  file says them in TypeScript's own syntax, with nothing for a browser to load.

## Checked

- The first run found 97 problems. None was a bug a user could see: most were DOM lookups
  typed `Element` where the code needs an input or a form, and callbacks typed from the empty
  function they start as. Three changed the code without changing what it does: the toast's
  timer moved off the function into a variable, `drawSvg` reads `mode` from its options, and
  the rules panel asks `"between" in report`.
- Two broken copies of `types.d.ts`, one asking for a field the server never sends and one
  with a field of the wrong type deep inside an import, each fail the golden check.
- ESLint, the Node tests on the real page in jsdom (ADR 0041), CRAP at most 8 and coverage
  all pass as before.

## Consequences

- Contributors run `npm run typecheck:js`, or pytest, after `npm ci`.
- The JSDoc adds about 330 lines to the modules, most of them one-line `@param` tags.
- Where the shop's golden answers have no example, the types are checked against nothing: a
  workspace's fields, a plan's marks, and the items of a list that is empty there.
- `types.d.ts` ships in the wheel and in the static demo's copy of `ui/`. No page asks for it.
- A TypeScript upgrade changes `package.json` and the lockfile together, as ESLint's does.
