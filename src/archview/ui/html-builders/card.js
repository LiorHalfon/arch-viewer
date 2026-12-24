// The hover cards' HTML: what a box's card and a line's card say. widgets.js puts them
// beside what they are about.

/** @import { LineRule, View, ViewEdge, ViewNode } from "../types" */

import { edgeFlags } from "../describe.js";
import { chainText, esc, num, plural, ZONE_NAMES } from "../text.js";

/** @param {ViewEdge[]} edges */
const sum = (edges) => edges.reduce((total, e) => total + e.count, 0);

/**
 * @param {string} label
 * @param {string} cls
 * @param {ViewEdge[]} edges
 */
function importsRow(label, cls, edges) {
  return `<div class="row"><span class="${cls}">${label}</span><span>${plural(edges.length, "box", "boxes")} · ${plural(sum(edges), "import")}</span></div>`;
}

/**
 * @param {string} label
 * @param {number | null} value
 */
function bar(label, value) {
  const width = Math.round(Math.max(0, Math.min(1, value || 0)) * 100);
  return `<span class="k">${label}</span><span class="bar"><i style="width:${width}%"></i></span><span>${num(value)}</span>`;
}

// `drag` when the box can be moved by hand.
/**
 * @param {ViewNode} node
 * @param {View} view
 * @param {boolean} drag
 */
export function cardHtml(node, view, drag) {
  const outs = view.edges.filter((e) => e.source === node.id);
  const ins = view.edges.filter((e) => e.target === node.id);
  const rows = importsRow("imports", "out", outs) + importsRow("imported by", "in", ins);
  if (node.kind === "external") {
    return `<div class="t">${esc(node.name)}</div><div class="k">third-party package</div>${rows}<div class="tip">click for details</div>`;
  }
  const kind = node.kind === "package" ? `package, ${plural(node.module_count, "module")}` : "module";
  const abstract = node.abstract ? ' <span class="k abs">abstract</span>' : "";
  const hint = [node.has_children ? "click to open" : "click for source", drag && "drag to move", "shift-click for details"].filter(Boolean).join(" · ");
  return `<div class="t">${esc(node.name)}${abstract}</div>
    <div class="k">${kind} · layer ${node.layer}</div>
    ${rows}
    <div class="bars">${bar("instability", node.instability)}${bar("abstractness", node.abstractness)}${bar("distance", node.distance)}</div>
    <div><span class="zone zone-${esc(node.zone)}">${esc(ZONE_NAMES[node.zone] || node.zone)}</span></div>
    <div class="tip">${hint}</div>`;
}

/**
 * @param {LineRule} rule
 * @param {(id: string) => string} nameOf
 */
function ruleHtml(rule, nameOf) {
  const chain = rule.chain ? `<div class="chain">${esc(chainText(rule, nameOf))}</div>` : "";
  return `<div class="rule">[${esc(rule.rule)}]</div>${chain}${rule.reason ? `<div class="why">${esc(rule.reason)}</div>` : ""}`;
}

// A line's card: the two boxes, its imports and what is wrong with it, then each rule
// it breaks with why that matters, when the rules file says (ADR 0031), and the chain
// of a rule it breaks through other code (ADR 0035). A line the plan removes will no
// longer break anything.
/**
 * @param {ViewEdge} edge
 * @param {(id: string) => string} [nameOf]
 */
export function lineCardHtml(edge, nameOf = (id) => id) {
  const planned = edge.planned && "planned, will be added";
  const flags = edge.removing ? ["will be removed"] : [planned, ...edgeFlags(edge)].filter(Boolean);
  const rules = edge.removing ? [] : edge.rules || [];
  return `<div class="t">${esc(nameOf(edge.source))} → ${esc(nameOf(edge.target))}</div>
    <div class="k">${[plural(edge.count, "import"), ...flags].join(" · ")}</div>
    ${rules.map((r) => ruleHtml(r, nameOf)).join("")}
    <div class="tip">click for the imports</div>`;
}
