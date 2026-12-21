// The colours of a box and of a line. On screen app.css styles the drawing, and only a
// colour scheme writes a fill; an export writes the same light colours into each element,
// so the file needs no stylesheet. Each paint is the attributes to add to the parts.

/** @import { ViewEdge, ViewNode } from "./types" */

import { boxFill, fillToken, inkFor, LIGHT } from "./colour.js";

const P = LIGHT;

// ---------- lines ----------

const COUNT_HALO = ` stroke="${P["--bg"]}" stroke-width="3" stroke-linejoin="round" paint-order="stroke"`;

const UNPAINTED = { line: "", arrow: "", count: "" };

const REMOVED = {
  line: ` fill="none" stroke="${P["--removing"]}" stroke-dasharray="3 4"`,
  arrow: ` fill="${P["--removing"]}" stroke="${P["--removing"]}" stroke-width="1"`,
  count: ` fill="${P["--removing"]}" font-size="10" text-decoration="line-through"${COUNT_HALO}`,
};

// A line that breaks a rule is orange, also when it goes up against the flow, as on the
// page. A planned line is purple unless it does either, so the problem shows.
/** @param {ViewEdge} edge */
function lineColour(edge) {
  if (edge.violation) return "--violation";
  if (edge.against) return "--danger";
  return edge.planned ? "--planned" : "--edge";
}

/** @param {ViewEdge} edge */
function lineDash(edge) {
  if (edge.violation || lineColour(edge) === "--planned") return ' stroke-dasharray="6 4"';
  return edge.type_checking ? ' stroke-dasharray="2 3"' : "";
}

// A line the plan removes is faded and struck through, whatever was wrong with it.
/**
 * @param {ViewEdge} edge
 * @param {boolean} exporting
 */
export function edgePaint(edge, exporting) {
  if (!exporting) return UNPAINTED;
  if (edge.removing) return REMOVED;
  const colour = P[lineColour(edge)];
  const count = edge.violation || edge.against ? colour : P["--muted"];
  return {
    line: ` fill="none" stroke="${colour}"${lineDash(edge)}`,
    arrow: ` fill="${edge.abstract ? P["--surface"] : colour}" stroke="${colour}" stroke-width="1"`,
    count: ` fill="${count}" font-size="10"${edge.violation ? ' font-weight="600"' : ""}${COUNT_HALO}`,
  };
}

// ---------- boxes ----------

// A box in a cycle, or with one inside, has a red name under every scheme.
/** @param {ViewNode} node */
const isRed = (node) => node.in_cycle || node.tangled;

// On screen: the scheme's fill and the label ink that reads on it, as inline styles
// over the stylesheet; under "none" the stylesheet's own fills apply. A red name keeps
// its colour and gets a halo it can be read against on any fill.
/**
 * @param {ViewNode} node
 * @param {string} scheme
 * @param {string | undefined} key
 * @param {Record<string, string>} palette
 */
export function screenPaint(node, scheme, key, palette) {
  const token = scheme === "none" || node.planned ? null : fillToken(node, scheme, key);
  if (!token) return { shape: "", name: "", sub: "" };
  /** @param {string} fill */
  const inkOn = (fill) => inkFor(palette[fill] || LIGHT[fill]);
  const ink = inkOn(token);
  return {
    shape: ` style="fill:var(${token})"`,
    name: isRed(node)
      ? ` style="stroke:${inkOn("--danger")};stroke-width:3px;stroke-linejoin:round;paint-order:stroke"`
      : ` style="fill:${ink}"`,
    sub: ` style="fill:${ink};fill-opacity:.75"`,
  };
}

// Purple and dashed, whatever the scheme: it is not built yet.
const PLANNED = {
  shape: ` fill="${P["--planned-fill"]}" stroke="${P["--planned"]}" stroke-width="2" stroke-dasharray="5 4"`,
  name: ` fill="${P["--planned"]}" font-size="14" font-weight="600"`,
  sub: ` fill="${P["--planned"]}" fill-opacity=".75" font-size="14"`,
};

/** @param {ViewNode} node */
function boxStroke(node) {
  if (node.kind === "external") return "--mod-stroke";
  if (node.abstract) return "--abs-stroke";
  if (node.in_cycle) return "--danger";
  return node.kind === "package" ? "--pkg-stroke" : "--mod-stroke";
}

/**
 * @param {ViewNode} node
 * @param {string} fill
 */
function exportShape(node, fill) {
  const dash = node.kind === "external" ? ' stroke-dasharray="4 3"' : "";
  return ` fill="${fill}" stroke="${P[boxStroke(node)]}" stroke-width="${node.kind === "module" ? 2 : 1}"${dash}`;
}

const NAME_HALO = ` stroke="${inkFor(P["--danger"])}" stroke-width="3" stroke-linejoin="round" paint-order="stroke"`;

// `plain` when no scheme fills the box, so a red name needs no halo.
/**
 * @param {ViewNode} node
 * @param {string} ink
 * @param {boolean} plain
 */
function exportName(node, ink, plain) {
  if (!isRed(node)) return ` fill="${ink}" font-size="14"`;
  return ` fill="${P["--danger"]}" font-size="14" font-weight="600"${plain ? "" : NAME_HALO}`;
}

// In an export: everything app.css would have set, in light colours.
/**
 * @param {ViewNode} node
 * @param {string} scheme
 * @param {string | undefined} key
 */
export function exportPaint(node, scheme, key) {
  if (node.planned) return PLANNED;
  const external = node.kind === "external";
  const plain = external || scheme === "none";
  const fill = external ? "none" : P[boxFill(node, scheme, key)];
  const ink = plain ? P[external ? "--muted" : "--text"] : inkFor(fill);
  return {
    shape: exportShape(node, fill),
    name: exportName(node, ink, plain),
    sub: plain ? ` fill="${P["--muted"]}" font-size="14"` : ` fill="${ink}" fill-opacity=".75" font-size="14"`,
  };
}
