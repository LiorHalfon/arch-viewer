// One sentence per box and per line, for a reader who sees the element without the
// diagram around it: a screen reader, or an agent that was handed the element because
// someone selected it in the browser. The short name reads first, as on screen, and
// the full id follows, so the sentence is both readable and exact. What a plan adds
// says "planned: ... will be added"; what it takes out, "... will be removed".

/** @import { ViewEdge, ViewNode, Zone } from "./types" */

import { chainText, plural } from "./text.js";

/** @type {Partial<Record<Zone, string>>} */
const ZONES = { pain: "in the zone of pain", useless: "in the zone of uselessness" };

/** @param {ViewNode} node */
function what(node) {
  if (node.kind === "external") return `third-party package ${node.id}`;
  const size = node.kind === "package" && node.module_count ? `, ${plural(node.module_count, "module")}` : "";
  return `${node.kind} ${node.id}${size}`;
}

// Counted from every line of this view, the hidden ones too (lines.js), so the sentence
// can name more lines than the map draws.
/**
 * @param {ViewNode} node
 * @param {ViewEdge[]} edges
 */
function links(node, edges) {
  const out = edges.filter((e) => e.source === node.id);
  const into = edges.filter((e) => e.target === node.id);
  if (!out.length && !into.length) return "no lines to or from it here";
  /** @param {ViewEdge[]} lines */
  const imports = (lines) => {
    const total = lines.reduce((sum, e) => sum + e.count, 0);
    return total > lines.length ? ` (${plural(total, "import")})` : "";
  };
  const from = out.length ? `imports ${plural(out.length, "component")} here${imports(out)}` : "imports nothing here";
  const to = into.length ? `${plural(into.length, "component")} here ${into.length === 1 ? "imports" : "import"} it${imports(into)}` : "nothing here imports it";
  return node.kind === "external" ? to : `${from}; ${to}`;
}

/** @param {ViewNode} node */
function remarks(node) {
  const zone = ZONES[node.zone];
  return [
    node.abstract && "Abstract.",
    node.in_cycle && "In a cycle at this level.",
    node.tangled && "Has a cycle inside.",
    zone && `${zone[0].toUpperCase()}${zone.slice(1)}.`,
    node.planned && node.note && `Note: ${node.note.replace(/\.$/, "")}.`,
  ].filter(Boolean);
}

// "shipping (module shop.orders.checkout.shipping): imports 2 components here; 2
//  components here import it. In a cycle at this level. In the zone of pain."
//
// "planned: loyalty (module shop.orders.checkout.loyalty) will be added: imports
//  1 component here; 1 component here imports it. Note: points earned on the paid order."
/**
 * @param {ViewNode} node
 * @param {ViewEdge[]} [edges]
 */
export function describeNode(node, edges = []) {
  const head = node.planned ? `planned: ${node.name} (${what(node)}) will be added` : `${node.name} (${what(node)})`;
  return [`${head}: ${links(node, edges)}.`, ...remarks(node)].join(" ");
}

// Why the rules a line breaks matter, when the rules file says (ADR 0031): " Why: …".
// A why comes one sentence per line; a sentence for one reader runs them together.
/** @param {ViewEdge} edge */
function why(edge) {
  const reasons = (edge.rules || []).flatMap((r) => (r.reason ? [r.reason.split("\n").join(" ")] : []));
  return reasons.length ? `. Why: ${reasons.map((r) => (/[.!?]$/.test(r) ? r : `${r}.`)).join(" ")}` : "";
}

// Where a line leads when a rule is broken through other code (ADR 0035).
/**
 * @param {ViewEdge} edge
 * @param {(id: string) => string} nameOf
 */
const leads = (edge, nameOf) => (edge.rules || []).filter((r) => r.chain).map((r) => `. ${chainText(r, nameOf)}`).join("");

// What is wrong with a line, then what kind of import it is. One the plan removes is gone,
// and nothing is wrong with it any more.
/** @param {ViewEdge} edge */
export function edgeFlags(edge) {
  if (edge.removing) return [];
  return [
    edge.violation && "breaks a rule",
    edge.in_cycle && (edge.against ? "in a cycle, against the flow" : "in a cycle"),
    edge.abstract && "to an abstraction",
    edge.type_checking && "for type checking only",
  ].filter(Boolean);
}

// "discounts imports shipping: 1 import, in a cycle
//  (shop.orders.checkout.discounts → shop.orders.checkout.shipping)"
// "receipt imports cart: 1 import, breaks a rule (… → …). Why: <the rule's reason>"
// "receipt imports cart: 1 import (… → …) will be removed"
/**
 * @param {ViewEdge} edge
 * @param {(id: string) => string} [nameOf]
 */
export function describeEdge(edge, nameOf = (id) => id) {
  const head = `${nameOf(edge.source)} imports ${nameOf(edge.target)}: ${plural(edge.count, "import")}`;
  const sentence = `${[head, ...edgeFlags(edge)].join(", ")} (${edge.source} → ${edge.target})`;
  if (edge.planned) return `planned: ${sentence} will be added${leads(edge, nameOf)}${why(edge)}`;
  return edge.removing ? `${sentence} will be removed` : `${sentence}${leads(edge, nameOf)}${why(edge)}`;
}

// "add" for what a plan adds, "remove" for what it takes out, or null: the value of an
// element's data-plan attribute.
/** @param {{ planned?: boolean, removing?: boolean }} item */
export const planMark = (item) => (item.planned ? "add" : item.removing ? "remove" : null);

// The same facts as attributes, for a script or an agent that reads the markup.
/** @param {ViewEdge} edge */
export function edgeStatus(edge) {
  return /** @type {const} */ (["violation", "against", "in_cycle", "abstract", "type_checking"]).filter((k) => edge[k]).map((k) => k.replace("_", "-")).join(" ");
}
