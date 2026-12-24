// The HTML of one box's details in the side panel, and of the table of every box's
// metrics.

/** @import { ViewEdge, ViewNode, Zone } from "../types" */

/** @typedef {"name" | "fan_in" | "fan_out" | "instability" | "abstractness" | "distance" | "zone"} Column */

import { esc, num, plural, ZONE_NAMES } from "../text.js";

// ---------- one box ----------

/** @param {ViewEdge} edge */
const linkMarks = (edge) => [
  edge.violation && ' <span class="badge warn">rule</span>',
  edge.planned && ' <span class="badge plan">will be added</span>',
  edge.removing && ' <span class="badge plan">will be removed</span>',
].filter(Boolean).join("");

// `pick` gives the box at the other end of a line.
/**
 * @param {ViewEdge[]} edges
 * @param {(edge: ViewEdge) => string} pick
 * @param {(id: string) => string} short
 */
function linkList(edges, pick, short) {
  if (!edges.length) return '<p class="hint">none</p>';
  return `<ul class="links">${edges.map((e) => `<li data-s="${esc(e.source)}" data-t="${esc(e.target)}">${esc(short(pick(e)))} <span class="n">(${e.count})</span>${linkMarks(e)}</li>`).join("")}</ul>`;
}

/** @param {{ zone: Zone }} node */
function zoneHtml({ zone }) {
  const name = ZONE_NAMES[zone];
  return zone === "pain" || zone === "useless" ? `<span class="zone zone-${zone}">${name}</span>` : name;
}

// The lines on screen are this view's, so the panel says what else instability counts.
/** @param {ViewNode} node */
function countedFrom({ instability, ca, ce }) {
  return instability === null ? "" : ` <span class="hint">imports ${plural(ce, "module")}, imported by ${ca}, in the whole project</span>`;
}

/** @param {ViewNode} node */
function metricsFacts(node) {
  if (node.kind === "external") return "";
  return `
      <dt>Instability I</dt><dd>${num(node.instability)}${countedFrom(node)}</dd>
      <dt>Abstractness A</dt><dd>${num(node.abstractness)}</dd>
      <dt>Distance D</dt><dd>${num(node.distance)}</dd>
      <dt>Zone</dt><dd>${zoneHtml(node)}</dd>
      <dt></dt><dd><button class="link" data-explain>What do these mean?</button></dd>`;
}

// A planned box has no file yet: its panel says so, with the plan's note.
/** @param {ViewNode} node */
function plannedNote(node) {
  if (!node.planned) return "";
  return `<p class="plan-note"><span class="badge plan">will be added</span> Planned, not built yet.${node.note ? ` ${esc(node.note)}` : ""}</p>`;
}

// Each button's data-act names what report.js does for it.
/** @param {ViewNode} node */
function actionButtons(node) {
  return `<div class="actions">
       ${node.has_children ? '<button data-act="open">Open</button>' : ""}
       ${node.kind === "module" && !node.planned ? '<button data-act="source">Source</button>' : ""}
       <button data-act="neighbours">Focus neighbours</button>
       <button data-act="reaches" title="Everything this depends on, directly or not">What it reaches</button>
       <button data-act="reached" title="Everything that depends on this, directly or not">What reaches it</button>
     </div>`;
}

/** @param {ViewNode} node */
export function boxTitle(node) {
  return `<h2>${esc(node.name)} ${node.abstract ? '<span class="badge abs">abstract</span>' : ""}${node.in_cycle ? ' <span class="badge">cycle</span>' : ""}</h2><div class="sub">${esc(node.id)}</div>`;
}

/**
 * @param {ViewNode} node
 * @param {ViewEdge[]} edges
 * @param {(id: string) => string} short
 */
export function boxHtml(node, edges, short) {
  const incoming = edges.filter((e) => e.target === node.id);
  const outgoing = edges.filter((e) => e.source === node.id);
  return `${plannedNote(node)}${actionButtons(node)}
     <dl class="facts">
       <dt>Kind</dt><dd>${node.kind}${node.kind === "package" ? `, ${plural(node.module_count, "module")}` : ""}</dd>
       <dt>Layer</dt><dd>${node.layer}</dd>
       <dt>Imports</dt><dd>${node.fan_out}</dd>
       <dt>Imported by</dt><dd>${node.fan_in}</dd>
       ${metricsFacts(node)}
     </dl>
     <h3>Depends on</h3>${linkList(outgoing, (e) => e.target, short)}
     <h3>Depended on by</h3>${linkList(incoming, (e) => e.source, short)}`;
}

// ---------- the metrics table ----------

/** @type {[Column, string][]} */
const COLUMNS = [
  ["name", "Box"], ["fan_in", "In"], ["fan_out", "Out"], ["instability", "I"], ["abstractness", "A"], ["distance", "D"], ["zone", "Zone"],
];

// By the column `key`, boxes without a value last when `descending`, then by name.
/**
 * @param {ViewNode[]} nodes
 * @param {Column} key
 * @param {boolean} descending
 */
function sortedBoxes(nodes, key, descending) {
  return [...nodes].sort((a, b) => {
    const x = a[key] ?? -1, y = b[key] ?? -1;
    const order = typeof x === "string" ? x.localeCompare(String(y)) : x - Number(y);
    return (descending ? -order : order) || a.name.localeCompare(b.name);
  });
}

/** @param {ViewNode} node */
const metricsRow = (node) => `<tr data-id="${esc(node.id)}">
        <td>${esc(node.name)}${node.abstract ? ' <span class="badge abs">abs</span>' : ""}</td><td>${node.fan_in}</td><td>${node.fan_out}</td>
        <td>${num(node.instability)}</td><td>${num(node.abstractness)}</td><td>${num(node.distance)}</td>
        <td><span class="zone zone-${node.zone}">${ZONE_NAMES[node.zone]}</span></td></tr>`;

/** @param {string} root */
export const tableTitle = (root) => `<h2>Metrics</h2><div class="sub">${esc(root)} · I = instability, A = abstractness, D = |A + I − 1| · <button class="link" data-explain>What do these mean?</button></div>`;

// Every box but the third-party ones, which have no metrics.
/**
 * @param {ViewNode[]} nodes
 * @param {Column} sortKey
 * @param {boolean} descending
 */
export function metricsTable(nodes, sortKey, descending) {
  const arrow = descending ? " ▾" : " ▴";
  const heads = COLUMNS.map(([key, label]) => `<th data-k="${key}">${label}${key === sortKey ? arrow : ""}</th>`).join("");
  const rows = sortedBoxes(nodes.filter((n) => n.kind !== "external"), sortKey, descending).map(metricsRow).join("");
  return `<table class="metrics"><thead><tr>${heads}</tr></thead><tbody>${rows}</tbody></table>`;
}
