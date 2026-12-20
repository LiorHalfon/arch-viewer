# 27. The viewer's app.js, split into modules by responsibility

Date: 2026-12-13

The pizzeria this names became `examples/shop` (ADR 0030).

## Status

Accepted. No requirement changes; the viewer behaves as before. Amended by ADR 0040: what
the panel, the drawer, the bars and the hover cards say is made in modules of its own, and
the page modules have tests.

## Context

`ui/app.js` had grown to 1,364 lines: the state, the requests, the hash, the zoom, the
drawing and dragging, the focus, every side panel, the file drawer, quick find, the
toolbar, the menus and the start-up. Every viewer change touched it, two changes at
once collided in it, and its pure logic (the hash, the queries, the focus, the zoom
arithmetic) could only be tested through a browser. The modules split out before it
(`layout.js`, `draw.js`, `zoom.js`, ...) had Node tests; `app.js` had none.

## Decision

- **One module per responsibility, none over about 250 lines, each with a header that
  says what it does.** `app.js` (108 lines) starts the viewer and wires the rest:

  | Module | What it holds |
  |---|---|
  | `view.js` | show one place: load, lay out, draw, fill the bars, put back the zoom; reanalyze and the `--watch` poll |
  | `toolbar.js` | the header's stats and Rules button, View and Export menus, the legend, the notes under the diagram |
  | `files.js` | the file drawer and quick find |
  | `report.js` | side panels about a box and the whole view: details, cycles, rules, metrics, the demo's note |
  | `panel.js` | the side panel itself, and a line's imports, a file's source, the warnings |
  | `diagram.js` | layout, drawing, dragging, the focus |
  | `stage.js` | zoom and pan, and each place's remembered zoom |
  | `navigation.js` | the URL hash, going somewhere, the breadcrumbs |
  | `options.js` | the options kept in `localStorage` |
  | `api.js` | requests, the snapshot, the view and tree caches |
  | `state.js` | the one state object and helpers that read it |

- **No module imports one that imports it back.** The modules form layers, each
  importing only those below it. Where a lower module has to start something above it
  (a click on a box opens the side panel; the hash shows a place; a pinned focus
  redraws the notes and the legend; a new file in the panel redraws the drawer), it
  takes a callback, and `app.js` passes the function in: `onDiagram`, `onPlace`,
  `onSourceChange`, and the handlers of `bindButtons` and `bindMenus`. A plain
  ES-module cycle would have worked in the browser, but the viewer of a tool that
  marks cycles red should not have one.

- **Pure logic moves out of DOM code, with Node tests.** `text.js` (escaping, plurals,
  short names, a cycle's and the warnings' one-line text), `focus.js` (which boxes and
  lines a focus lights up; what a box reaches), `keys.js` (which key asks for what),
  the hash and query builders in `navigation.js` and `api.js`, and the fit, clamp and
  box arithmetic added to `zoom.js`. They run under `tests/ui/` like the others.

- **Still plain ES modules, no build step, no new dependency.** `index.html` loads
  `app.js` alone, which imports the rest. The static snapshot (ADR 0022) copies the
  whole `ui/` folder, so the demo needs no change.

## Checked

A Playwright script drove the viewer on `examples/pizzeria` through 63 steps (drill
down, hover, every panel, the legend, the drawer, quick find, the zoom keys, the wheel,
a drag and Reset layout, a pan, the filters, the menus, Reanalyze, a phone's width, a
reload) and recorded the page after each: the markup of the diagram, the panel, the
drawer, the bars and the legend, the hash, the scroll, the zoom and `localStorage`.
The recordings before and after the split are identical, with no console errors, both
under `archview serve` and on the static site built by `scripts/build_pages.py`.

## Consequences

- A viewer change now touches the module for its part, so two changes at once meet
  in `app.js` only when both add wiring.
- `app.js` names every callback it hands out, so following a click from a box to the
  panel means reading `app.js` once.
- `widgets.js`, `describe.js` and `draw.js` keep their own copies of `esc` and
  `plural`; folding them into `text.js` is left for a change that touches them.
