// What the side panel reports about a box and about the whole view: a box's details
// and the focus buttons, the cycles broken into loops, the rule problems from
// archview check, the metrics table, the metrics explained, and a demo's note.

import { api, planQuery } from "./api.js";
import { loopsIn } from "./cycles.js";
import { flash, focusOn, pin, unfocus } from "./diagram.js";
import { neighbours, reach } from "./focus.js";
import { edgeKey } from "./layout.js";
import { enterOrOpen } from "./navigation.js";
import { importItems, openEdge, openPanel, openSource, select } from "./panel.js";
import { $, nodeById, short, state, toast } from "./state.js";
import { cycleText, esc, leadThere, num, plural } from "./text.js";
import { renderMetricsPanel, ZONE_NAMES } from "./widgets.js";

function linkList(edges, pick) {
  if (!edges.length) return '<p class="hint">none</p>';
  const marks = (e) => (e.violation ? ' <span class="badge warn">rule</span>' : "")
    + (e.planned ? ' <span class="badge plan">will be added</span>' : "")
    + (e.removing ? ' <span class="badge plan">will be removed</span>' : "");
  return `<ul class="links">${edges.map((e) => `<li data-s="${esc(e.source)}" data-t="${esc(e.target)}">${esc(short(pick(e)))} <span class="n">(${e.count})</span>${marks(e)}</li>`).join("")}</ul>`;
}

export function openNode(node) {
  const view = state.view;
  const incoming = view.edges.filter((e) => e.target === node.id);
  const outgoing = view.edges.filter((e) => e.source === node.id);
  const zone = node.zone === "pain" || node.zone === "useless" ? `<span class="zone zone-${node.zone}">${ZONE_NAMES[node.zone]}</span>` : ZONE_NAMES[node.zone];
  const metrics = node.kind === "external" ? "" : `
      <dt>Instability I</dt><dd>${num(node.instability)}</dd>
      <dt>Abstractness A</dt><dd>${num(node.abstractness)}</dd>
      <dt>Distance D</dt><dd>${num(node.distance)}</dd>
      <dt>Zone</dt><dd>${zone}</dd>
      <dt></dt><dd><button class="link" data-explain>What do these mean?</button></dd>`;
  // A planned box has no file yet: its panel says so, with the plan's note.
  const planned = node.planned
    ? `<p class="plan-note"><span class="badge plan">will be added</span> Planned, not built yet.${node.note ? ` ${esc(node.note)}` : ""}</p>` : "";
  const body = openPanel(
    `<h2>${esc(node.name)} ${node.abstract ? '<span class="badge abs">abstract</span>' : ""}${node.in_cycle ? ' <span class="badge">cycle</span>' : ""}</h2><div class="sub">${esc(node.id)}</div>`,
    `${planned}<div class="actions">
       ${node.has_children ? '<button data-act="open">Open</button>' : ""}
       ${node.kind === "module" && !node.planned ? '<button data-act="source">Source</button>' : ""}
       <button data-act="neighbours">Focus neighbours</button>
       <button data-act="reaches" title="Everything this depends on, directly or not">What it reaches</button>
       <button data-act="reached" title="Everything that depends on this, directly or not">What reaches it</button>
     </div>
     <dl class="facts">
       <dt>Kind</dt><dd>${node.kind}${node.kind === "package" ? `, ${plural(node.module_count, "module")}` : ""}</dd>
       <dt>Layer</dt><dd>${node.layer}</dd>
       <dt>Imports</dt><dd>${node.fan_out}</dd>
       <dt>Imported by</dt><dd>${node.fan_in}</dd>
       ${metrics}
     </dl>
     <h3>Depends on</h3>${linkList(outgoing, (e) => e.target)}
     <h3>Depended on by</h3>${linkList(incoming, (e) => e.source)}`,
  );
  select(`#graph g.node[data-id="${CSS.escape(node.id)}"]`);
  const actions = {
    open: () => enterOrOpen(node.id),
    source: () => openSource(node.id),
    neighbours: () => pin(neighbours(view.edges, node.id), `${node.name} and its neighbours`, false, node.id),
    reaches: () => pin(reach(state.view.edges, node.id, true), `what ${node.name} reaches`, true, node.id),
    reached: () => pin(reach(state.view.edges, node.id, false), `what reaches ${node.name}`, true, node.id),
  };
  body.querySelectorAll("[data-act]").forEach((b) => { b.onclick = actions[b.dataset.act]; });
  const explain = body.querySelector("[data-explain]");
  if (explain) explain.onclick = openMetricsPanel;
  body.querySelectorAll(".links li").forEach((li) => {
    li.onclick = () => openEdge(view.edges.find((e) => e.source === li.dataset.s && e.target === li.dataset.t));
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
  const view = state.view;
  const counts = new Map(view.edges.map((e) => [edgeKey(e.source, e.target), e.count]));
  const loopKeys = (loop) => loop.map((id, i) => edgeKey(id, loop[(i + 1) % loop.length]));
  const linesIn = (members) => view.edges.filter((e) => members.has(e.source) && members.has(e.target)).map((e) => edgeKey(e.source, e.target));
  const tangles = view.cycles.map((members) => ({ members, ...loopsIn(members, view.edges) }));
  const loopText = (loop) => [...loop, loop[0]].map(short).join(" → ");
  const total = tangles.reduce((n, t) => n + t.loops.length, 0);
  const more = tangles.some((t) => t.more);
  const body = openPanel(
    `<h2>Cycles at this level</h2><div class="sub">${plural(view.cycles.length, "cycle")}, made of ${total}${more ? "+" : ""} ${total === 1 && !more ? "loop" : "loops"}</div>`,
    `<p class="hint">The boxes are in an order that leaves few imports going up. Those are red, or orange when they also break a rule. Another order can be just as good.</p>
     <p class="cycles-head"><button id="cycles-all">Highlight all</button> <span class="hint">hover a loop to light it up, click to keep it lit</span></p>
     ${tangles.map((t, i) => `<section data-tangle="${i}">
       <h3 class="group cycle-row" data-tangle="${i}">${esc(cycleText(t.members, short))}</h3>
       <div class="hint loop-count">${t.more ? `the first ${t.loops.length} loops, shortest first` : plural(t.loops.length, "loop")}</div>
       <ul class="links loops">${t.loops.map((loop, j) => `<li class="cycle-row" data-tangle="${i}" data-loop="${j}">
         <div>${esc(loopText(loop))}</div>
         <div class="n">imports along it: ${loopKeys(loop).map((k) => counts.get(k)).join(", ")}</div></li>`).join("")}</ul>
     </section>`).join("")}`,
  );
  const restore = () => (state.sticky ? focusOn(state.sticky.ids, state.sticky) : unfocus());
  const light = (row, ids, edges, label) => {
    row.onmouseenter = () => focusOn(ids, { strict: true, edges });
    row.onmouseleave = restore;
    row.onclick = () => pin(ids, label, true, null, null, edges);
  };
  body.querySelectorAll(".cycle-row").forEach((row) => {
    const t = tangles[Number(row.dataset.tangle)];
    const members = new Set(t.members);
    if (row.dataset.loop === undefined) return light(row, members, new Set(linesIn(members)), cycleText(t.members, short));
    const loop = t.loops[Number(row.dataset.loop)];
    light(row, new Set(loop), new Set(loopKeys(loop)), loopText(loop));
  });
  const everyBox = new Set(view.cycles.flat());
  light($("cycles-all"), everyBox, new Set(view.cycles.flatMap((c) => linesIn(new Set(c)))), "every cycle");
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
  // At a workspace's top level `/api/check` returns the workspace report (ADR 0012): the
  // rules between packages, plus each package's own report. Anywhere else, one project.
  const workspace = Boolean(report.between);
  const order = (r) => [...r.problems.filter((p) => p.fails), ...r.problems.filter((p) => !p.fails)];
  const failingIn = (r) => r.problems.filter((p) => p.fails).length
    + (r.scopes || []).reduce((n, s) => n + failingIn(s), 0);
  const lists = [];  // every list of imports shown, in order: data-p indexes into it across all sections
  const failing = (workspace ? [report.between, ...report.packages] : [report])
    .reduce((n, r) => n + failingIn(r), 0);
  const listed = (imports) => (imports.length
    ? `<ul class="imports" data-p="${lists.push(imports) - 1}">${importItems(imports.slice(0, 20), true)}</ul>` : "");
  // A rule broken through other code (ADR 0035): the first chain step by step, then the
  // imports that start the others.
  const chained = ([first, ...others]) => listed(first) + (others.length
    ? `<div class="sub">${esc(leadThere(others.length, "more import"))}</div>${listed(others.map((c) => c[0]))}` : "");
  const card = (p) => {
    const what = p.kind === "cycle" ? cycleText(p.components, short) : p.components.join(" → ");
    const known = p.baselined ? ` · ${p.baselined} in the baseline` : "";
    const status = p.fails ? "" : p.baselined ? " (known)" : " (reported only)";
    return `<div class="problem ${p.fails ? "" : "known"}">
      <div class="head">${esc(p.kind.replace("_", " "))}: ${esc(what)}${status}</div>
      <div class="sub">${esc(p.rule)} · ${p.chains ? `indirect, ${leadThere(p.count)}` : plural(p.count, p.kind === "cycle" ? "edge" : "import")}${known}</div>
      ${p.reason ? `<div class="reason"><b>Why:</b> ${esc(p.reason)}</div>` : ""}
      <div class="hint">${esc(p.hint)}</div>
      ${p.chains ? chained(p.chains) : listed(p.imports)}
    </div>`;
  };
  const section = (r, empty) => {
    const problems = order(r);
    const unused = r.unused_allowances.length
      ? `<h3>Allowed but unused</h3><ul class="links">${r.unused_allowances.map((u) => `<li>${esc(u.from)} → ${esc(u.to)}</li>`).join("")}</ul>` : "";
    const warnings = r.warnings.length
      ? `<h3>Warnings</h3><ul class="links">${r.warnings.map((w) => `<li>${esc(w.message)}</li>`).join("")}</ul>` : "";
    return (problems.length ? problems.map(card).join("") : empty) + unused + warnings;
  };
  const none = '<p class="hint">No problems.</p>';
  const scopeSection = (s) => `<h3 class="group">${esc(s.project)}</h3><div class="sub">${esc(s.rules)} · ${plural(s.components.length, "component")}</div>`
    + section(s, none);
  const scopes = (r) => (r.scopes || []).map(scopeSection).join("");
  const packageSection = (p) => `<h3 class="group">${esc(p.package)}</h3><div class="sub">${plural(p.components.length, "component")}</div>`
    + section(p, none) + scopes(p);
  const [counted, content] = workspace
    ? [plural(report.between.components.length, "package"),
      `<h3 class="group">Between packages</h3>${section(report.between, none)}${report.packages.map(packageSection).join("")}`]
    : [plural(report.components.length, "component"),
      section(report, (report.scopes || []).length ? "" : none) + scopes(report)];
  const body = openPanel(
    `<h2>${failing ? plural(failing, "failing problem") : "Rules pass"}</h2><div class="sub">${esc(state.project.rules)} · ${counted}</div>`,
    content,
  );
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
  const nodes = state.view.nodes.filter((n) => n.kind !== "external");
  const columns = [
    ["name", "Box"], ["fan_in", "In"], ["fan_out", "Out"], ["instability", "I"], ["abstractness", "A"], ["distance", "D"], ["zone", "Zone"],
  ];
  let sortKey = "distance";
  let descending = true;
  const render = () => {
    const sorted = [...nodes].sort((a, b) => {
      const x = a[sortKey] ?? -1, y = b[sortKey] ?? -1;
      const order = typeof x === "string" ? x.localeCompare(y) : x - y;
      return (descending ? -order : order) || a.name.localeCompare(b.name);
    });
    const rows = sorted.map((n) => `<tr data-id="${esc(n.id)}">
        <td>${esc(n.name)}${n.abstract ? ' <span class="badge abs">abs</span>' : ""}</td><td>${n.fan_in}</td><td>${n.fan_out}</td>
        <td>${num(n.instability)}</td><td>${num(n.abstractness)}</td><td>${num(n.distance)}</td>
        <td><span class="zone zone-${n.zone}">${ZONE_NAMES[n.zone]}</span></td></tr>`).join("");
    const body = openPanel(
      `<h2>Metrics</h2><div class="sub">${esc(state.root)} · I = instability, A = abstractness, D = |A + I − 1| · <button class="link" data-explain>What do these mean?</button></div>`,
      `<table class="metrics"><thead><tr>${columns.map(([k, label]) => `<th data-k="${k}">${label}${k === sortKey ? (descending ? " ▾" : " ▴") : ""}</th>`).join("")}</tr></thead><tbody>${rows}</tbody></table>`,
    );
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
