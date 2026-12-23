# 44. The viewer's JavaScript is type-checked in strict mode

Date: 2026-12-22

## Status

Accepted. Finishes what ADR 0043 left for later: tsc now checks the viewer in strict mode.

## Context

ADR 0043 turned on tsc for the viewer with `strict` off. Once its types were in, strict
mode still found 1,069 problems in the 39 modules (TypeScript 7.1.2):

- 773 values with no type, 627 of them parameters. Without `strict` such a value is
  `any`, and tsc checks nothing that flows through it.
- 201 values that may be null or undefined and were used without a check: a DOM lookup,
  `state.view` before a view is shown, a `data-` attribute.
- 7 caught errors, which strict mode types as `unknown`.
- 88 others, mostly a call passing one of the above where a type is needed.

## Decision

- **`jsconfig.json` sets `"strict": true`** for every module, `types.d.ts` and the
  payload check.
- **The work went one module at a time, from the bottom up.** While it went on, a second
  config extended `jsconfig.json` with strict on and listed the modules already done.
  A module joined only once every module it imports had, so a strict module never read
  an untyped one. The leaves came first (`layout.js`, `colour.js`, `text.js`, ...), then
  each level above them, up to `app.js`. Both configs had to pass at every commit. When
  the list held all 39 modules, `jsconfig.json` turned strict on and the second config
  was deleted.
- **No `any`.** `tests/test_ui_js.py` fails on `any` inside a JSDoc type or in
  `types.d.ts`. `GraphvizJSON` was `Record<string, any>`; it now lists the fields
  `layout.js` reads. A value whose shape the code cannot know is `unknown` and is checked
  before use: the saved options, a plan read from the URL, a caught error.
- **`api()` answers `unknown`.** Each caller names the payload it asked for, as in
  `/** @type {View} */ (await api(...))`. tsc cannot see what the server sends; the
  golden check of ADR 0043 is what holds `types.d.ts` to it.
- **Values the page has once it runs.** `state.js` has `projectSummary()`, `shownView()`,
  `shownLayout()`, `shownRoot()` and `viz()`. Each returns the value, or throws
  `archview: a view is not loaded yet`. Code that runs only once a view is drawn reads
  them, so it needs no check at each read, and a read that comes too early fails with
  the name of what was missing.
- **`$` for the page's own elements, `$maybe` for the rest.** `$(id)` returns an
  `HTMLElement`, and `tests/test_ui_js.py` fails when it asks for an id `index.html` does
  not have. `$maybe(id)` may return null, for elements the code writes into the page,
  such as the stats bar's buttons and the notes. The stage's frame got an id,
  `stage-wrap`, so the hover card and quick find no longer reach it through
  `parentElement`.
- **A cast stands in for TypeScript's `!`.** JSDoc has no non-null assertion. Where the
  code knows a value is there, a cast says so: a `data-` attribute the same module wrote,
  as in `/** @type {string} */ (g.dataset.id)`, or the SVG it just drew. There are 94
  casts now, against 39 before.
- **`messageOf(error)`** in `text.js` gives a caught `Error`'s message, or what was thrown
  as text.

## Rejected approaches

- **Strict mode in one change.** A thousand findings in one diff can't be reviewed, and
  the branch can't merge until all of them are fixed. Module by module, each step passed
  both configs and could have merged on its own.
- **tsc's "infer types from usage" fix.** Tried on `zoom.js`, it wrote mostly `any`.
- **`any` where a type is hard to say.** It turns the check off for every value it
  reaches. `unknown` makes the code check instead.
- **`$` returning `HTMLElement | null`.** All 99 lookups of the page's fixed elements
  would need a check that cannot fail. The page-id test checks the same thing once.

## Checked

- The 414 Node tests on the real page in jsdom pass, and none of them changed.
- In `src/archview/ui/`, 41 files changed: about 1,600 lines in and 340 out, most of
  them `@param` tags (579) and typedefs (31).
- A few fixes changed code without changing what a user sees:
  - `drawSvg`'s options had their JSDoc in two blocks, so tsc never read their types.
  - `drag.js` took a `Storage`, but a page showing a plan passes null. It worked only
    because a `try` swallowed the error. It now takes `Storage | null`.
  - A filter changed before the first view arrived asked the server for the place
    "null". It now waits for that view, which reads the filters as it loads.
  - The box details, the metrics table and the diagram find their box or line by a
    `data-` attribute. A row whose box or line is not in the view is skipped, where its
    click used to throw.
- ESLint passes with no warnings, and no function scores over 8 CRAP.
- In the browser, on `examples/shop` with and without its plan and on this repo: hover
  cards, dragging a box, a line's panel, box details and focus, the metrics table and
  chart, cycles, rules, a file's source, quick find, the filters, the every-line switch
  in the header and in the phone-width strip, and adding to and removing from a plan.
  The console showed no error. A box moved on a page with a plan stayed out of
  localStorage.

## Consequences

- tsc fails on a new function whose parameters have no types.
- A value that may be null is checked, or read through one of `state.js`'s helpers.
- `npm run typecheck:js` runs one config, as it did before the work began.
