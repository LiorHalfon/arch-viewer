// archview viewer: one root at a time, laid out by Graphviz (viz-js) and drawn by
// draw.js, drill down by click. This module starts the viewer and wires the others
// together: it hands each one the actions that belong to a module above it, so no
// module imports one that imports it back.
//
//   view.js        show one place; reanalyze
//   toolbar.js     header stats, Rules button, View and Export menus, legend, notes
//   planpanel.js   the Plan panel: what will be added, kept in the URL hash
//   files.js       file drawer and quick find
//   report.js      side panel: a box's details, cycles, rules, metrics, demo note
//   panel.js       side panel itself; a line's imports, a file's source, warnings
//   diagram.js     layout, drawing, dragging, focus
//   stage.js       zoom and pan
//   navigation.js  the URL hash, going somewhere, breadcrumbs
//   options.js     options kept in the browser
//   api.js         requests, the snapshot, the caches
//   state.js       the shared state
//
// What the panel, the drawer, the bars and the hover cards say is made in html-builders/.
// Its modules and the rest (draw.js, paint.js, layout.js, colour.js, zoom.js, focus.js,
// keys.js, text.js, ...) do not touch the page.

/** @import { ProjectSummary, Snapshot } from "./types" */

import { api, loadSnapshot } from "./api.js";
import { bindBackground, clearFocus, onDiagram, redraw } from "./diagram.js";
import { bindFinder, bindTreeToggle, drawTree, openFinder, toggleTree } from "./files.js";
import { keyAction } from "./keys.js";
import { NARROW, narrowStart } from "./narrow.js";
import { bindHash, bindHome, enterOrOpen, here, onPlace } from "./navigation.js";
import { applyOptions, loadOptions, paletteFromCss } from "./options.js";
import { bindPanel, closePanel, onSourceChange, openEdge, openSource } from "./panel.js";
import { bindPlan } from "./planpanel.js";
import { openAbout, openNode } from "./report.js";
import { bindStage, bindZoomButtons, hand, toggleHelp } from "./stage.js";
import { $, projectSummary, state } from "./state.js";
import { esc, messageOf } from "./text.js";
import { bindButtons, bindMenuClosing, bindMenus, legend, notes, rulesButton } from "./toolbar.js";
import { poll, reanalyze, show } from "./view.js";

/** @type {Record<string, () => void>} */
const ACTIONS = {
  close: () => {
    if (!$("keys-help").hidden) return toggleHelp(false);
    closePanel();
    if (state.sticky) clearFocus();
  },
  up: () => $("up").click(),
  "zoom-in": () => $("zoom-in").click(),
  "zoom-out": () => $("zoom-out").click(),
  fit: () => $("zoom-fit").click(),
  reanalyze,
  files: toggleTree,
  find: openFinder,
  help: () => toggleHelp(),
  hand: () => hand(true),
};

// Where a key lands (keys.js): a text field keeps every key, a control keeps Space.
const TEXT = "input:not([type=checkbox], [type=radio], [type=button]), textarea, select, [contenteditable]";
const CONTROL = "button, summary, a[href], input, [tabindex]";
/** @param {Partial<Element> | null} el the key's target: an element, or the window or the document */
const focusOf = (el) => (el?.matches?.(TEXT) ? "text" : el?.matches?.(CONTROL) ? "control" : "page");

function bindKeys() {
  addEventListener("keydown", (e) => {
    const action = keyAction(e, focusOf(e.target));
    if (!action) return;
    // Cmd or Ctrl with + − 0 would zoom the page; Space would scroll it.
    e.preventDefault();
    ACTIONS[action]();
  });
}

function bind() {
  onPlace(show);
  onDiagram({ details: openNode, open: enterOrOpen, source: openSource, line: openEdge, focus: () => { notes(); legend(); } });
  onSourceChange(drawTree);
  bindTreeToggle();
  bindHome();
  bindZoomButtons();
  bindStage();
  bindButtons({ onReanalyze: reanalyze });
  bindPanel();
  // Before the first view there is nothing to show again: it reads the filters as it loads.
  bindMenus({ onFilter: () => { if (state.root) show(state.root, state.package, { refit: true }); } });
  bindBackground();
  bindMenuClosing();
  bindHash();
  bindKeys();
  bindFinder();
  bindPlan();
}

// A saved map (ADR 0022) cannot read the source again or take a plan. Its note opens
// unless the snapshot says not to, before the first view, so that view is fitted beside it.
/**
 * @param {Snapshot} snapshot
 * @param {boolean} narrow
 */
function savedMap({ about, about_open: open }, narrow) {
  $("reanalyze").hidden = true;
  $("plan-menu").hidden = true;
  $("about").hidden = !about;
  $("about").classList.add("hint");
  if (about && open !== false && !narrow) openAbout();
}

async function start() {
  loadOptions();
  // On a phone's width the diagram comes first: no drawer, no legend, no note (V22).
  const narrow = matchMedia(NARROW).matches;
  if (narrow) ({ options: state.options, held: state.held } = narrowStart(state.options));
  applyOptions();
  bind();
  state.palette = paletteFromCss();
  // Label ink is picked from the fill's colour in code, so a theme change redraws.
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
    state.palette = paletteFromCss();
    redraw();
  });
  try {
    state.snapshot = await loadSnapshot();
    [state.viz, state.project] = await Promise.all([Viz.instance(), /** @type {Promise<ProjectSummary>} */ (api("/api/project"))]);
  } catch (error) {
    $("graph").innerHTML = `<p class="hint">Could not start: ${esc(messageOf(error))}</p>`;
    return;
  }
  state.isWorkspace = !!projectSummary().workspace;
  rulesButton();
  if (projectSummary().watching) poll();
  if (state.snapshot) savedMap(state.snapshot, narrow);
  const place = here();
  state.linkPlan = place.plan;
  show(place.root, place.package);
}

start();
