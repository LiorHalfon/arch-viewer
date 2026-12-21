// What the side panel reports about a box and about the whole view: a box's details
// and the focus buttons, the cycles broken into loops, the rule problems from
// archview check, the metrics table, the metrics explained, and a demo's note. What
// each says is made in html-builders/: box.js, cycles.js and rules.js. This opens it
// and makes it answer the mouse.

import { api, planQuery } from "./api.js";
import { flash, focusOn, pin, unfocus } from "./diagram.js";
import { neighbours, reach } from "./focus.js";
import { boxHtml, boxTitle, metricsTable, tableTitle } from "./html-builders/box.js";
import { cyclesHtml, cyclesTitle, linesAmong, loopKeys, loopText, tanglesIn } from "./html-builders/cycles.js";
import { rulesHtml } from "./html-builders/rules.js";
import { enterOrOpen } from "./navigation.js";
import { openEdge, openPanel, openSource, select } from "./panel.js";
import { $, nodeById, short, state, toast } from "./state.js";
import { cycleText, esc } from "./text.js";
import { renderMetricsPanel } from "./widgets.js";

export function openNode(node) {
  const { edges } = state.view;
  const body = openPanel(boxTitle(node), boxHtml(node, edges, short));
  select(`#graph g.node[data-id="${CSS.escape(node.id)}"]`);
  const actions = {
    open: () => enterOrOpen(node.id),
    source: () => openSource(node.id),
    neighbours: () => pin(neighbours(edges, node.id), `${node.name} and its neighbours`, false, node.id),
    reaches: () => pin(reach(state.view.edges, node.id, true), `what ${node.name} reaches`, true, node.id),
    reached: () => pin(reach(state.view.edges, node.id, false), `what reaches ${node.name}`, true, node.id),
  };
  body.querySelectorAll("[data-act]").forEach((b) => { b.onclick = actions[b.dataset.act]; });
  const explain = body.querySelector("[data-explain]");
  if (explain) explain.onclick = openMetricsPanel;
  body.querySelectorAll(".links li").forEach((li) => {
    li.onclick = () => openEdge(edges.find((e) => e.source === li.dataset.s && e.target === li.dataset.t));
  });
}

export function openMetricsPanel() {
  $("view-menu").open = false;
  const body = openPanel(`<h2>What instability, abstractness and zones mean</h2><div class="sub">${esc(state.root)}</div>`, "");
  state.metricsPanel = renderMetricsPanel(body, state.view, state.view.threshold ?? 0.3, {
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
export function openCycles(tangle = null) {
  const { cycles, edges } = state.view;
  const tangles = tanglesIn(state.view);
  const body = openPanel(cyclesTitle(tangles), cyclesHtml(tangles, edges, short));
  const restore = () => (state.sticky ? focusOn(state.sticky.ids, state.sticky) : unfocus());
  const light = (row, ids, edges, label) => {
    row.onmouseenter = () => focusOn(ids, { strict: true, edges });
    row.onmouseleave = restore;
    row.onclick = () => pin(ids, label, true, null, null, edges);
  };
  body.querySelectorAll(".cycle-row").forEach((row) => {
    const t = tangles[Number(row.dataset.tangle)];
    const members = new Set(t.members);
    if (row.dataset.loop === undefined) return light(row, members, new Set(linesAmong(edges, members)), cycleText(t.members, short));
    const loop = t.loops[Number(row.dataset.loop)];
    light(row, new Set(loop), new Set(loopKeys(loop)), loopText(loop, short));
  });
  light($("cycles-all"), new Set(cycles.flat()), new Set(cycles.flatMap((c) => linesAmong(edges, new Set(c)))), "every cycle");
  if (tangle !== null) body.querySelector(`section[data-tangle="${tangle}"]`)?.scrollIntoView({ block: "nearest" });
}

export async function openRules() {
  let report;
  try {
    const pkg = state.package ? `?package=${encodeURIComponent(state.package)}` : "";
    report = await api(`/api/check${pkg}${planQuery(pkg ? "&" : "?")}`);
  } catch (error) {
    toast(error.message);
    return;
  }
  const { title, body: html, lists } = rulesHtml(report, state.project.rules, short);
  const body = openPanel(title, html);
  body.querySelectorAll(".imports[data-p]").forEach((ul) => {
    const imports = lists[Number(ul.dataset.p)];
    ul.querySelectorAll("li").forEach((li) => {
      const imp = imports[Number(li.dataset.n)];
      li.onclick = () => openSource(imp.importer, imp.line);
    });
  });
}

export function openMetricsTable() {
  $("view-menu").open = false;
  const { nodes } = state.view;
  let sortKey = "distance";
  let descending = true;
  const render = () => {
    const body = openPanel(tableTitle(state.root), metricsTable(nodes, sortKey, descending));
    $("panel-title").querySelector("[data-explain]").onclick = openMetricsPanel;
    body.querySelectorAll("th").forEach((th) => {
      th.onclick = () => { descending = th.dataset.k === sortKey ? !descending : true; sortKey = th.dataset.k; render(); };
    });
    body.querySelectorAll("tbody tr").forEach((tr) => { tr.onclick = () => openNode(nodeById(tr.dataset.id)); });
  };
  render();
}

// A static demo's note (ADR 0022).
export function openAbout() {
  openPanel("<h2>About this demo</h2>", state.snapshot.about).classList.add("about");
  state.aboutOpen = true;
  $("about").classList.remove("hint");
}
