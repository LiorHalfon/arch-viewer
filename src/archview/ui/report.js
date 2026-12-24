// What the side panel reports about a box and about the whole view: a box's details
// and the focus buttons, the cycles broken into loops, the rule problems from
// archview check, the metrics table, the metrics explained, and a demo's note. What
// each says is made in html-builders/: box.js, cycles.js and rules.js. This opens it
// and makes it answer the mouse.

/** @import { Report, ViewNode, WorkspaceReport } from "./types" */
/** @import { Column } from "./html-builders/box.js" */

import { api, planQuery } from "./api.js";
import { flash, focusOn, pin, unfocus } from "./diagram.js";
import { neighbours, reach } from "./focus.js";
import { boxHtml, boxTitle, metricsTable, tableTitle } from "./html-builders/box.js";
import { allFocus, cyclesHtml, cyclesTitle, loopFocus, loopText, tangleFocus, tanglesIn } from "./html-builders/cycles.js";
import { rulesHtml } from "./html-builders/rules.js";
import { enterOrOpen } from "./navigation.js";
import { openEdge, openPanel, openSource, select } from "./panel.js";
import { $, $$, $maybe, nodeById, projectSummary, short, shownRoot, shownView, state, toast } from "./state.js";
import { cycleText, esc, messageOf } from "./text.js";
import { renderMetricsPanel } from "./widgets.js";

/** @param {ViewNode} node */
export function openNode(node) {
  const { edges } = shownView();
  const body = openPanel(boxTitle(node), boxHtml(node, edges, short));
  select(`#graph g.node[data-id="${CSS.escape(node.id)}"]`);
  /** @type {Record<string, () => void>} */
  const actions = {
    open: () => enterOrOpen(node.id),
    source: () => openSource(node.id),
    neighbours: () => pin(neighbours(edges, node.id), `${node.name} and its neighbours`, false, node.id),
    reaches: () => pin(reach(shownView().edges, node.id, true), `what ${node.name} reaches`, true, node.id),
    reached: () => pin(reach(shownView().edges, node.id, false), `what reaches ${node.name}`, true, node.id),
  };
  $$("[data-act]", body).forEach((b) => { b.onclick = actions[/** @type {string} */ (b.dataset.act)]; });
  const explain = /** @type {HTMLElement | null} */ (body.querySelector("[data-explain]"));
  if (explain) explain.onclick = openMetricsPanel;
  $$(".links li", body).forEach((li) => {
    const edge = edges.find((e) => e.source === li.dataset.s && e.target === li.dataset.t);
    if (edge) li.onclick = () => openEdge(edge);
  });
}

export function openMetricsPanel() {
  /** @type {HTMLDetailsElement} */ ($("view-menu")).open = false;
  const body = openPanel(`<h2>What instability, abstractness and zones mean</h2><div class="sub">${esc(shownRoot())}</div>`, "");
  const view = shownView();
  state.metricsPanel = renderMetricsPanel(body, view, view.threshold ?? 0.3, {
    onHoverBox: (id) => {
      if (state.sticky) return;
      if (id) focusOn(new Set([id]));
      else unfocus();
    },
    onClickBox: flash,
  });
}

// The cycles at this level, each broken into the loops it is made of. Hovering a
// row lights it up on the diagram; a click keeps it lit.
/** @param {number | null} [tangle] */
export function openCycles(tangle = null) {
  const tangles = tanglesIn(shownView());
  const body = openPanel(cyclesTitle(tangles), cyclesHtml(tangles, short));
  const restore = () => (state.sticky ? focusOn(state.sticky.ids, state.sticky) : unfocus());
  /** @type {(row: HTMLElement, focus: { ids: Set<string>, edges: Set<string> }, label: string) => void} */
  const light = (row, { ids, edges }, label) => {
    row.onmouseenter = () => focusOn(ids, { strict: true, edges });
    row.onmouseleave = restore;
    row.onclick = () => pin(ids, label, true, null, null, edges);
  };
  $$(".cycle-row", body).forEach((row) => {
    const t = tangles[Number(row.dataset.tangle)];
    if (row.dataset.loop === undefined) return light(row, tangleFocus(t), cycleText(t.members, short));
    const loop = t.loops[Number(row.dataset.loop)];
    light(row, loopFocus(t, loop), loopText(loop, short));
  });
  // cyclesHtml always writes this button into the panel.
  light(/** @type {HTMLElement} */ ($maybe("cycles-all")), allFocus(tangles), "every cycle");
  if (tangle !== null) body.querySelector(`section[data-tangle="${tangle}"]`)?.scrollIntoView({ block: "nearest" });
}

export async function openRules() {
  /** @type {Report | WorkspaceReport} */
  let report;
  try {
    const pkg = state.package ? `?package=${encodeURIComponent(state.package)}` : "";
    report = /** @type {Report | WorkspaceReport} */ (await api(`/api/check${pkg}${planQuery(pkg ? "&" : "?")}`));
  } catch (error) {
    toast(messageOf(error));
    return;
  }
  const { title, body: html, lists } = rulesHtml(report, projectSummary().rules, short);
  const body = openPanel(title, html);
  $$(".imports[data-p]", body).forEach((ul) => {
    const imports = lists[Number(ul.dataset.p)];
    ul.querySelectorAll("li").forEach((li) => {
      const imp = imports[Number(li.dataset.n)];
      li.onclick = () => openSource(imp.importer, imp.line);
    });
  });
}

export function openMetricsTable() {
  /** @type {HTMLDetailsElement} */ ($("view-menu")).open = false;
  const { nodes } = shownView();
  /** @type {Column} */
  let sortKey = "distance";
  let descending = true;
  const betweenPackages = state.isWorkspace && !state.package;
  const render = () => {
    const body = openPanel(tableTitle(shownRoot()), metricsTable(nodes, sortKey, descending, betweenPackages));
    /** @type {HTMLElement} */ ($("panel-title").querySelector("[data-explain]")).onclick = openMetricsPanel;
    body.querySelectorAll("th").forEach((th) => {
      th.onclick = () => { descending = th.dataset.k === sortKey ? !descending : true; sortKey = /** @type {Column} */ (th.dataset.k); render(); };
    });
    $$("tbody tr", body).forEach((tr) => {
      const node = nodeById(/** @type {string} */ (tr.dataset.id));
      if (node) tr.onclick = () => openNode(node);
    });
  };
  render();
}

// A saved map's note (ADR 0022): a demo's by default, or one titled by the snapshot.
export function openAbout() {
  openPanel(`<h2>${esc(state.snapshot?.about_title ?? "About this demo")}</h2>`, state.snapshot?.about ?? "").classList.add("about");
  state.aboutOpen = true;
  $("about").classList.remove("hint");
}
