// The viewer's state, one object every module reads and writes, and the helpers that
// read it: the element finder, names relative to the project on screen, and the toast.

/** @import { ProjectSummary, Snapshot, Tree, View, VizInstance } from "./types" */
/** @import { Layout, Place, Route, Sides } from "./layout.js" */
/** @import { Plan } from "./plan.js" */

import { PANEL_DEFAULT } from "./resize.js";
import { parentName, shortName } from "./text.js";

// An element of the page, index.html, by its id; a test holds every id asked for here to
// one the page has. An element the viewer draws itself may not be there: $maybe.
/** @param {string} id */
export const $ = (id) => /** @type {HTMLElement} */ (document.getElementById(id));
/** @param {string} id */
export const $maybe = (id) => document.getElementById(id);

// Every element `selector` finds under `root`. The viewer's selectors find HTML elements,
// and tsc cannot read a selector, so this says so once for every caller.
/**
 * @param {string} selector
 * @param {ParentNode} [root]
 */
export const $$ = (selector, root = document) => /** @type {NodeListOf<HTMLElement>} */ (root.querySelectorAll(selector));

/**
 * @typedef {{ tests: boolean, externals: boolean, everyLine: boolean, colour: string, legend: boolean,
 *   tree: boolean, panel: number }} Options  what the viewer keeps in the browser between visits
 * @typedef {{ ids: Set<string>, label: string, strict: boolean, root: string | null, pick: string | null,
 *   edges: Set<string> | null }} Pinned  a focus that stays (focus.js lights it)
 */

export const state = {
  viz: /** @type {VizInstance | null} */ (null),
  project: /** @type {ProjectSummary | null} */ (null),
  isWorkspace: false,   // the server has a [archview.workspace] table
  package: /** @type {string | null} */ (null),  // the workspace member currently drilled into, or null at its top
  root: /** @type {string | null} */ (null),
  view: /** @type {View | null} */ (null),
  layout: /** @type {Layout | null} */ (null),  // Graphviz's layout of the current view (layout.js)
  moved: /** @type {Map<string, Place>} */ (new Map()),  // boxes moved by hand in the current view
  routes: /** @type {Record<string, Route>} */ ({}),  // the current view's edge routes (Graphviz's, or routed again after a drop)
  views: /** @type {Map<string, View>} */ (new Map()),  // "root=..&package=..&externals=..&hide_tests=.." -> view payload
  places: /** @type {Map<string, { zoom: number, at: { x: number, y: number } }>} */ (new Map()),  // "package|root" -> the zoom and where the drawing sat
  zoom: 1,
  natural: { w: 0, h: 0 },
  box: /** @type {{ x: number, y: number, w: number, h: number } | null} */ (null),  // the drawn svg's viewBox, in layout units
  room: /** @type {Sides | null} */ (null),  // the room around the drawing on the stage, in pixels (frame)
  sticky: /** @type {Pinned | null} */ (null),  // while a focus is pinned
  openLine: /** @type {string | null} */ (null),  // the edgeKey of the line whose panel is open
  metricsPanel: /** @type {{ mark: (id: string | null) => void } | null} */ (null),  // the metrics panel's handle while it is open
  pendingFlash: /** @type {string | null} */ (null),  // a box quick find picked, flashed once its level is shown
  trees: /** @type {Map<string, Tree>} */ (new Map()),  // "package|root|tests" -> tree payload
  expanded: /** @type {Set<string>} */ (new Set()),  // package ids opened in place in the file drawer
  source: /** @type {string | null} */ (null),  // module whose source is in the panel
  snapshot: /** @type {Snapshot | null} */ (null),  // {about, answers, ...} when the page is a static snapshot (ADR 0022)
  aboutOpen: false,     // the snapshot's note is in the panel
  linkPlan: /** @type {Plan | null} */ (null),  // the plan made in the viewer, read from the URL hash (plan.js)
  planOpen: false,      // the plan is in the panel
  options: /** @type {Options} */ ({ tests: false, externals: false, everyLine: false, colour: "role", legend: true, tree: true, panel: PANEL_DEFAULT }),
  held: /** @type {Partial<Options>} */ ({}),  // saved options a narrow start overrode, kept until changed here (V22)
  palette: /** @type {Record<string, string> | null} */ (null),  // the theme's colour tokens, read from app.css, for label ink
};

// The project summary, the view on screen and its layout. The viewer loads the project
// before anything else runs, and code that reads a view runs once one is drawn, so these
// are there when asked for. One that is not is a bug, and says so.
/**
 * @template T
 * @param {T | null} value
 * @param {string} what
 * @returns {T}
 */
function loaded(value, what) {
  if (value === null) throw new Error(`archview: ${what} is not loaded yet`);
  return value;
}
export const projectSummary = () => loaded(state.project, "the project");
export const shownView = () => loaded(state.view, "a view");
export const shownLayout = () => loaded(state.layout, "a layout");
export const shownRoot = () => loaded(state.root, "a root");
export const viz = () => loaded(state.viz, "Graphviz");

// A view payload carries its own project/separator/language (ADR 0012: each workspace
// member, or the workspace itself, has its own) - fall back to the plain project
// summary before the first view has loaded.
const shown = () => state.view ?? projectSummary();
export const sep = () => shown().separator || ".";
export const fileSuffix = () => (shown().language === "python" ? ".py" : "");
const project = () => shown().project;
/** @param {string} id */
export const short = (id) => shortName(id, project(), sep());
/** @param {string} id */
export const parentOf = (id) => parentName(id, project(), sep());

/** @param {string} id */
export const nodeById = (id) => shownView().nodes.find((n) => n.id === id);

// Where a box's centre is: where it was dropped, or where Graphviz put it.
/** @param {string} id */
export const centre = (id) => state.moved.get(id) || shownLayout().nodes[id];

// `state.project`'s counts (failing rules, warnings) are always workspace-wide once
// inside a workspace - `/api/project` has no `package=` (ADR 0012) - so the Rules
// button and the stats use this to say so plainly while browsing one package, rather
// than reading as if the numbers were scoped to it.
export function insideAPackage() {
  return state.isWorkspace && !!state.package;
}

let toastTimer = 0;

/** @param {string} message */
export function toast(message) {
  const el = $("toast");
  el.textContent = message;
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, 2400);
}
