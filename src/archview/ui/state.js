// The viewer's state, one object every module reads and writes, and the helpers that
// read it: the element finder, names relative to the project on screen, and the toast.

/** @import { ProjectSummary, Snapshot, Tree, View, VizInstance } from "./types" */

import { PANEL_DEFAULT } from "./resize.js";
import { parentName, shortName } from "./text.js";

export const $ = (id) => document.getElementById(id);

// Every element `selector` finds under `root`. The viewer's selectors find HTML elements,
// and tsc cannot read a selector, so this says so once for every caller.
/**
 * @param {string} selector
 * @param {ParentNode} [root]
 */
export const $$ = (selector, root = document) => /** @type {NodeListOf<HTMLElement>} */ (root.querySelectorAll(selector));

export const state = {
  viz: /** @type {VizInstance | null} */ (null),
  project: /** @type {ProjectSummary | null} */ (null),
  isWorkspace: false,   // the server has a [archview.workspace] table
  package: null,        // the workspace member currently drilled into, or null at its top
  root: null,
  view: /** @type {View | null} */ (null),
  layout: null,         // Graphviz's layout of the current view (layout.js)
  moved: new Map(),     // boxes moved by hand in the current view: id -> {x, y}
  routes: {},           // the current view's edge routes (Graphviz's, or routed again after a drop)
  views: /** @type {Map<string, View>} */ (new Map()),  // "root=..&package=..&externals=..&hide_tests=.." -> view payload
  places: new Map(),    // "package|root" -> {zoom, at}: the zoom and where the drawing sat
  zoom: 1,
  natural: { w: 0, h: 0 },
  box: null,            // the drawn svg's viewBox, in layout units
  room: null,           // the room around the drawing on the stage, in pixels (frame)
  sticky: null,         // {ids, label} while a focus is pinned
  openLine: null,       // the edgeKey of the line whose panel is open
  metricsPanel: null,   // the metrics panel's handle while it is open
  pendingFlash: null,   // a box quick find picked, flashed once its level is shown
  trees: /** @type {Map<string, Tree>} */ (new Map()),  // "package|root|tests" -> tree payload
  expanded: new Set(),  // package ids opened in place in the file drawer
  source: null,         // module whose source is in the panel
  snapshot: /** @type {Snapshot | null} */ (null),  // {about, answers} when the page is a static snapshot (ADR 0022)
  aboutOpen: false,     // the snapshot's note is in the panel
  linkPlan: null,       // the plan made in the viewer, read from the URL hash (plan.js)
  planOpen: false,      // the plan is in the panel
  options: { tests: false, externals: false, everyLine: false, colour: "role", legend: true, tree: true, panel: PANEL_DEFAULT },
  held: {},             // saved options a narrow start overrode, kept until changed here (V22)
  palette: null,        // the theme's colour tokens, read from app.css, for label ink
};

// A view payload carries its own project/separator/language (ADR 0012: each workspace
// member, or the workspace itself, has its own) - fall back to the plain project
// summary before the first view has loaded.
export const sep = () => (state.view ? state.view.separator : state.project.separator) || ".";
export const fileSuffix = () => ((state.view ? state.view.language : state.project.language) === "python" ? ".py" : "");
const project = () => (state.view ? state.view.project : state.project.project);
export const short = (id) => shortName(id, project(), sep());
export const parentOf = (id) => parentName(id, project(), sep());

export const nodeById = (id) => state.view.nodes.find((n) => n.id === id);

// Where a box's centre is: where it was dropped, or where Graphviz put it.
export const centre = (id) => state.moved.get(id) || state.layout.nodes[id];

// `state.project`'s counts (failing rules, warnings) are always workspace-wide once
// inside a workspace - `/api/project` has no `package=` (ADR 0012) - so the Rules
// button and the stats use this to say so plainly while browsing one package, rather
// than reading as if the numbers were scoped to it.
export function insideAPackage() {
  return state.isWorkspace && !!state.package;
}

let toastTimer = 0;

export function toast(message) {
  const el = $("toast");
  el.textContent = message;
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, 2400);
}
