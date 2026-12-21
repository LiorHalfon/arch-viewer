// The diagram: a view laid out by Graphviz (layout.js) and drawn by draw.js, boxes
// dragged and their lines routed again, and the focus that lights boxes and lines up.
// What a click on a box or a line opens, and what follows a change of focus, app.js
// says through onDiagram, so this module needs nothing above it.

/** @import { View, ViewEdge, ViewNode } from "./types" */

import { enableDrag, layoutKey, loadMoved, saveMoved } from "./drag.js";
import { drawSvg, edgeGeometry } from "./draw.js";
import { lit } from "./focus.js";
import { boxesAt, clearOfBoxes, clusterFrames, edgeKey, extent, layoutView, routesAfterMove, straightLine } from "./layout.js";
import { quietLines, stillHidden } from "./lines.js";
import { planSize } from "./plan.js";
import { drawingAt, frame, handHeld, setZoom } from "./stage.js";
import { $, centre, nodeById, projectSummary, short, state } from "./state.js";
import { hideCard, showCard, showLineCard } from "./widgets.js";

/**
 * `details(node)`, `open(id)` and `source(id)` for a click on a box, `line(edge)` for
 * a click on a line, and `focus()` after a focus is pinned or cleared.
 * @typedef {{ details: (node: ViewNode) => void, open: (id: string) => void, source: (id: string) => void,
 *   line: (edge: ViewEdge) => void, focus: () => void }} DiagramHandlers
 */

/** @type {DiagramHandlers} */
let on = { details() {}, open() {}, source() {}, line() {}, focus() {} };

/** @param {DiagramHandlers} handlers */
export function onDiagram(handlers) {
  on = handlers;
}

/** @param {View} view */
export function draw(view) {
  const graph = $("graph");
  graph.innerHTML = "";
  hideCard();
  state.box = null;
  if (!state.layout) {
    graph.innerHTML = '<p class="hint">Nothing to show at this level.</p>';
    return;
  }
  const at = positions();
  const clusters = clusterFrames(state.layout, at);
  const box = drawingBox(at, clusters);
  graph.innerHTML = drawSvg(view, state.layout, {
    positions: at, routes: state.routes, clusters, box, weighted: true, scheme: state.options.colour, palette: state.palette,
    quiet: quietLines(view, state.options.everyLine), open: state.openLine,
  });
  state.natural = { w: box.w, h: box.h };
  state.box = box;
  const svg = graph.querySelector("svg");
  wire(svg, view);
  enableDrag(svg, { toSvgPoint: (e) => svgPoint(svg, e), onMove: previewMove, onDrop: dropBox, onCancel: redraw, panning: handHeld });
}

// ---------- layout and dragging ----------

const browserStorage = (() => {
  try { return window.localStorage; } catch { return null; }
})();

// While a plan is on screen, moved boxes are kept for this page only: nothing about a
// plan goes into localStorage (ADR 0025), and the code's own layout stays as it was.
const storage = () => (state.project?.plan || planSize(state.linkPlan) ? null : browserStorage);

const viewKey = () => layoutKey({
  repo: projectSummary().repo, project: state.view.project, package: state.package,
  root: state.root, externals: state.options.externals, hideTests: state.options.tests,
});

// Lay the view out with Graphviz, then put back the boxes moved in it before.
/** @param {View} view */
export function layOut(view) {
  state.layout = view.nodes.length ? layoutView(state.viz, view) : null;
  state.moved = state.layout ? loadMoved(storage(), viewKey(), new Set(Object.keys(state.layout.nodes))) : new Map();
  state.routes = state.layout ? state.layout.routes : {};
  if (state.moved.size) state.routes = routesFor(new Set(state.moved.keys()), state.layout.routes);
}

export const positions = () => Object.fromEntries(state.moved);

function routesFor(moved, previous) {
  const started = performance.now();
  const routes = routesAfterMove(state.viz, state.layout, positions(), state.view.edges, previous, moved);
  console.debug("archview: rerouted in", Math.round(performance.now() - started), "ms");
  return routes;
}

export const drawingBox = (at, clusters) => extent(state.layout, at, state.routes, clusters);

function svgPoint(svg, e) {
  const p = svg.createSVGPoint();
  p.x = e.clientX;
  p.y = e.clientY;
  return p.matrixTransform(svg.getScreenCTM().inverse());
}

// The drawing's boxes and lines, each a <g> (draw.js).
const boxesOf = (svg) => /** @type {NodeListOf<SVGGElement>} */ (svg.querySelectorAll("g.node"));
const linesOf = (svg) => /** @type {NodeListOf<SVGGElement>} */ (svg.querySelectorAll("g.edge"));
// The boxes a drawn line joins, which draw.js writes on its group.
/** @param {SVGGElement} g */
const ends = (g) => ({ source: /** @type {string} */ (g.dataset.source), target: /** @type {string} */ (g.dataset.target) });

// While a box moves, its own lines follow as straight dashes; the rest stay.
function previewMove(id, by) {
  hideCard();
  const svg = $("graph").querySelector("svg");
  svg.querySelector(`g.node[data-id="${CSS.escape(id)}"]`).setAttribute("transform", `translate(${by.x} ${by.y})`);
  const from = centre(id);
  const at = { ...positions(), [id]: { x: from.x + by.x, y: from.y + by.y } };
  const keys = new Set(Object.keys(state.routes)), boxes = boxesAt(state.layout, at);
  linesOf(svg).forEach((g) => {
    if (g.dataset.source !== id && g.dataset.target !== id) return;
    const line = g.querySelector(".line");
    const route = clearOfBoxes(straightLine(state.layout, at, keys, ends(g)), Number(g.dataset.count), boxes);
    const geo = edgeGeometry(route, Number.parseFloat(line.getAttribute("stroke-width")) || 1);
    line.setAttribute("d", geo.d);
    g.querySelector(".hit").setAttribute("d", geo.d);
    g.querySelector(".arrow")?.setAttribute("points", geo.arrow);
    const count = g.querySelector(".count");
    if (count && geo.label) {
      count.setAttribute("x", String(geo.label[0]));
      count.setAttribute("y", String(geo.label[1]));
    }
    g.classList.add("preview");
  });
}

function dropBox(id, by) {
  const from = centre(id);
  state.moved.set(id, { x: from.x + by.x, y: from.y + by.y });
  saveMoved(storage(), viewKey(), state.moved);
  state.routes = routesFor(new Set([id]), state.routes);
  redraw();
  resetButton();
}

export function resetLayout() {
  state.moved = new Map();
  saveMoved(storage(), viewKey(), state.moved);
  state.routes = state.layout ? state.layout.routes : {};
  redraw();
  resetButton();
}

export function resetButton() {
  /** @type {HTMLButtonElement} */ ($("reset-layout")).disabled = !state.moved.size;
}

// Draw the current view again in place: same zoom, pinned focus, and every box that
// did not move where it was, though a drop grew the drawing on its top or left.
export function redraw() {
  if (!state.view) return;
  const at = drawingAt(), was = state.box;
  draw(state.view);
  setZoom(state.zoom);
  if (was && state.box) frame({ x: at.x + (state.box.x - was.x) * state.zoom, y: at.y + (state.box.y - was.y) * state.zoom });
  if (state.sticky) focusOn(state.sticky.ids, state.sticky);
}

/** @param {View} view */
function wire(svg, view) {
  svg.querySelectorAll("g.node").forEach((g) => {
    const id = g.dataset.id;
    const node = nodeById(id);
    g.onclick = (e) => {
      // A planned module has no source yet, so a click shows what the plan says of it.
      if (e.shiftKey || e.altKey || node.kind === "external" || (node.planned && !node.has_children)) return on.details(node);
      return node.has_children ? on.open(id) : on.source(id);
    };
    g.oncontextmenu = (e) => { e.preventDefault(); on.details(node); };
    g.onmouseenter = () => {
      if (svg.classList.contains("dragging")) return;
      if (!state.sticky) focusOn(new Set([id]));
      showCard($("stage").parentElement, node, state.view, g.getBoundingClientRect(), { drag: true });
      state.metricsPanel?.mark(id);
    };
    g.onmouseleave = () => {
      if (!state.sticky) unfocus();
      hideCard();
      state.metricsPanel?.mark(null);
    };
  });
  svg.querySelectorAll("g.edge").forEach((g) => {
    const { source, target } = g.dataset;
    const edge = view.edges.find((e) => e.source === source && e.target === target);
    g.onclick = () => on.line(edge);
    g.onmouseenter = (e) => {
      if (svg.classList.contains("dragging")) return;
      showLineCard($("stage").parentElement, edge, (id) => nodeById(id)?.name ?? short(id), { x: e.clientX, y: e.clientY });
    };
    g.onmouseleave = () => hideCard();
  });
}

// A click on the diagram's background clears a pinned focus.
export function bindBackground() {
  $("graph").onclick = (e) => {
    if (/** @type {Element} */ (e.target).closest("g.node, g.edge")) return;
    if (state.sticky) clearFocus();
  };
}

// ---------- focus (V10) ----------

export function focusOn(ids, pinned = null) {
  const svg = $("graph").querySelector("svg");
  if (!svg) return;
  svg.classList.add("focusing");
  const edges = [...linesOf(svg)];
  const { lines, boxes } = lit(edges.map(ends), ids, pinned);
  edges.forEach((g) => {
    const line = lines.get(edgeKey(g.dataset.source, g.dataset.target));
    g.classList.toggle("related", line.related);
    g.classList.toggle("out", line.out);
    g.classList.toggle("in", line.in);
  });
  boxesOf(svg).forEach((g) => {
    g.classList.toggle("related", boxes.has(g.dataset.id));
    g.classList.toggle("focus-root", !!pinned && pinned.root === g.dataset.id);
  });
}

// The lines of the view that are hidden now, for an export to leave out: a pinned focus
// shows its own, as it does on the page.
export function hiddenLines() {
  const pinned = state.sticky && lit(state.view.edges, state.sticky.ids, state.sticky).lines;
  return stillHidden(quietLines(state.view, state.options.everyLine), pinned, state.openLine);
}

export function unfocus() {
  const svg = $("graph").querySelector("svg");
  if (svg) svg.classList.remove("focusing");
}

// `pick`: the legend class this focus picks out, so its row shows as pressed.
// `edges`: the edgeKeys to light, when only some lines between the boxes belong.
/** @param {Set<string> | null} [edges] */
export function pin(ids, label, strict = true, root = null, pick = null, edges = null) {
  state.sticky = { ids, label, strict, root, pick, edges };
  focusOn(ids, state.sticky);
  on.focus();
}

export function clearFocus() {
  state.sticky = null;
  unfocus();
  on.focus();
}

// Two pulses of a ring around the box (a steady ring with reduced motion).
export function flash(id) {
  const g = document.querySelector(`#graph g.node[data-id="${CSS.escape(id)}"]`);
  if (!g) return;
  g.classList.remove("flash");
  void g.getBoundingClientRect();  // restart the animation
  g.classList.add("flash");
  g.addEventListener("animationend", () => g.classList.remove("flash"), { once: true });
}

export function flashInView(id) {
  document.querySelector(`#graph g.node[data-id="${CSS.escape(id)}"]`)?.scrollIntoView({ block: "nearest", inline: "nearest" });
  flash(id);
}
