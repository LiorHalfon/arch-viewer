# 41. No JavaScript function scores over 8 CRAP either

Date: 2026-12-20

## Status

Accepted. Amends ADR 0038 (which covered Python only), N6, ADR 0027 (the viewer's modules)
and ADR 0028 (what the root `package.json` installs).

## Context

ADR 0038 holds every Python function to a CRAP score of 8 and left the JavaScript for later:
the viewer in `src/archview/ui/` and the TypeScript reader in `src/archview/extract/`.

97 of their 656 functions were over 8. 22 had more than 8 paths. The other 75 had hardly any
tests, because most of them were in modules that need the page, and no test had a page.

## Decision

- **8 at most, for every JavaScript function**, checked by the same `scripts/crap.py`, in the
  same CI step, with the same formula. Exceptions go in the same `[tool.crap.exceptions]`,
  each with its own limit and a reason. There are none. The folders are in `[tool.crap]`;
  third-party files are the ones `eslint.config.js` ignores.

- **ESLint counts the complexity and V8 the coverage.** `scripts/crap.mjs` runs ESLint's own
  `complexity` rule, which scores each function on its own, as radon does. It counts `&&`,
  `||`, `??`, `?.`, `?:` and default values. With `pytest --cov`, every Node process the
  tests start writes what it ran to `.coverage-js` (`tests/conftest.py`). A function's
  coverage is the share of its own tokens that ran in any of them. Neither needs a new
  dependency.

- **The page modules are tested on the real page, in jsdom** (MIT, a dev dependency).
  `tests/ui/page.mjs` opens the real `index.html` with the real modules and the vendored
  Graphviz. The server is the only thing replaced: it gives its own answers for
  `examples/shop`, which pytest keeps as a golden file, so they cannot drift from what the
  server says. The viewer itself still has no build step and no dependency.

- **What the page says is made in modules that do not touch it.** The functions with more
  than 8 paths mostly built HTML, so that moved out into `ui/html-builders/`, and the colours
  into `ui/paint.js`. Each of these has plain Node tests; the builders' are in
  `tests/ui/html-builders/`:

  | Module | What it makes |
  |---|---|
  | `paint.js` | the colours of a box and a line, on screen and in an export |
  | `html-builders/card.js` | the hover cards |
  | `html-builders/tree.js` | the file drawer's rows |
  | `html-builders/box.js` | a box's details, the metrics table |
  | `html-builders/cycles.js` | the cycles panel, and the lines each loop lights up |
  | `html-builders/rules.js` | the report of `archview check` |
  | `html-builders/source.js` | a file's source, a line's imports, the warnings |
  | `html-builders/bars.js` | the stats, the Rules button, the notes |

  `report.js`, `panel.js`, `files.js`, `toolbar.js` and `widgets.js` put it on the page and
  make it answer the mouse.

## Rejected approaches

- **[crapper](https://github.com/unclebob/crapper)**, which ADR 0038 named as the first thing
  to try. Run here on 20 December 2026 against the code before the split, it scored 288
  functions, 75 of them over 8. 53 of those are also in the 97 above. It was not chosen
  because:
  - A fresh install stops at once: it uses a function that `tree-sitter-language-pack` 2.0
    removed. It ran only with an older version of that package pinned.
  - It reads coverage by line. 16 functions that never ran count as at least half covered,
    because the line that defines them ran.
  - It leaves out functions in object literals, which is how the viewer writes its handlers.
  - It has no exceptions, and no release to pin.

  It does see one thing ESLint's count does not: a long function made of many small ones,
  such as `wire` in `diagram.js` or `createFinder` in `widgets.js`.
- **A browser (Playwright) for the page's tests.** It is what ADR 0027 used once to compare
  before and after. In CI it would mean downloading a browser for every run, and the tests
  that need a real layout are few: jsdom gives every element a size of 0, so the tests set
  the stage's.
- **A hand-written stand-in for `document`**, as two of the tests had. It grows with every
  module it has to satisfy, and says nothing about `index.html`.

## Checked

Old and new code, side by side:

- `drawSvg` gives the same SVG for 404 views under every scheme, on screen and exported, with
  and without line widths and moved boxes (64,640 drawings).
- The page holds the same DOM, hash, zoom, scroll and `localStorage` after each of about
  4,700 steps over eight ways to open it, such as a static site, a phone's width and a plan.
- In Chromium, with a real mouse and keyboard, the page is the same after 24 more steps, such
  as dragging boxes, panning, zooming, resizing the panel, exporting and the shortcuts.
- The baked `snapshot.json` of the public demo is the same, and so is what the TypeScript
  reader prints for this repo's fixture, its `video/` and five other projects.

## Consequences

- The viewer's tests need `npm ci` at the root, and the Node that jsdom asks for: 22.22,
  24.15, or 26 and later. Without it they skip, and CI makes that an error.
- `uv run pytest --cov` has to come first, as for Python. After `node --test` alone there is
  no coverage to read.
- jsdom lays nothing out, so how the page looks is still checked by eye, and by the demo
  video's recording (ADR 0024).
