// Builds the diagram's SVG from a view payload and a Graphviz layout (layout.js).
// The markup keeps the DOM contract the rest of the viewer relies on: one
// `g.node[data-id]` per box and one `g.edge[data-source][data-target]` per edge.

/** @import { View, ViewEdge, ViewNode } from "./types" */
/** @import { Cluster, Layout, Place, Point, Positions, Route } from "./layout.js" */

/**
 * @typedef {{ positions: Positions, routes: Record<string, Route>, clusters: Cluster[],
 *   box: { x: number, y: number, w: number, h: number }, weighted: boolean, scheme: string,
 *   palette: Record<string, string>, quiet: Set<string>, open?: string | null, mode?: "export" }} Look
 *   how to draw a view: see drawSvg
 * @typedef {{ shape: string, name: string, sub: string }} Paint  the attributes of a box's parts
 */

import { classOf, legendRows, LIGHT } from "./colour.js";
import { describeEdge, describeNode, edgeStatus, planMark } from "./describe.js";
import { edgeKey } from "./layout.js";
import { edgePaint, exportPaint, screenPaint } from "./paint.js";
import { esc, shortName } from "./text.js";

/** @param {number} v */
const n = (v) => Number(v.toFixed(2));
/** @type {(p: Point) => string} */
const pt = ([x, y]) => `${n(x)},${n(y)}`;
/** @param {...(string | boolean | null | undefined)} names */
const classes = (...names) => names.filter(Boolean).join(" ");
/** @param {{ planned?: boolean, removing?: boolean }} item */
const planAttr = (item) => (planMark(item) ? ` data-plan="${planMark(item)}"` : "");

// Width in pixels at zoom 1: 1 for one import, about 4.6 for 94, never above 6.
// Lines against the flow and rule-break lines stay at least 2 wide.
/**
 * @param {number} count
 * @param {{ against?: boolean, violation?: boolean }} [flags]
 */
export function edgeWidth(count, { against = false, violation = false } = {}) {
  const width = Math.min(6, 1 + Math.log2(Math.max(1, count)) / 1.8);
  return against || violation ? Math.max(2, width) : width;
}

/**
 * @param {Route} route
 * @param {number} width
 */
export function edgeGeometry(route, width) {
  const p = route.points;
  let d = p.length ? `M${pt(p[0])}` : "";
  for (let i = 1; i + 2 < p.length; i += 3) d += `C${pt(p[i])} ${pt(p[i + 1])} ${pt(p[i + 2])}`;
  let arrow = "";
  if (route.tip && p.length) {
    const base = p[p.length - 1];
    const dx = route.tip[0] - base[0], dy = route.tip[1] - base[1];
    const len = Math.hypot(dx, dy) || 1;
    const half = 3.4 + width * 0.55;
    const [px, py] = [(-dy / len) * half, (dx / len) * half];
    arrow = /** @type {Point[]} */ ([route.tip, [base[0] + px, base[1] + py], [base[0] - px, base[1] - py]]).map(pt).join(" ");
  }
  return { d, arrow, label: route.label };
}

const P = LIGHT;

// Two short strokes across a removed line, at its count: a strike, readable in grey.
/**
 * @param {Point | null} label
 * @param {boolean} exporting
 */
function strike(label, exporting) {
  if (!label) return "";
  const [x, y] = label;
  const look = exporting ? ` stroke="${P["--removing"]}" stroke-width="1.5"` : "";
  return `<path class="strike" d="M${n(x - 9)},${n(y + 5)}L${n(x - 3)},${n(y - 5)}M${n(x + 3)},${n(y + 5)}L${n(x + 9)},${n(y - 5)}"${look}/>`;
}

// What is wrong with a line, or what kind of import it is. One the plan removes is gone,
// and nothing is wrong with it any more.
/** @param {ViewEdge} edge */
function flagClasses(edge) {
  if (edge.removing) return [];
  return [edge.in_cycle && "cycle", edge.against && "against", edge.violation && "violation", !edge.violation && edge.type_checking && "typing"];
}

// `marks` are the classes of the page's own state: a quiet line, the open line.
/**
 * @param {ViewEdge} edge
 * @param {string} marks
 */
const edgeClasses = (edge, marks) => classes("edge", ...flagClasses(edge), edge.abstract && "abstract", edge.planned && "planned", edge.removing && "removing", marks);

/** @param {ViewEdge} edge */
function edgeData(edge) {
  const status = edgeStatus(edge);
  return `data-source="${esc(edge.source)}" data-target="${esc(edge.target)}" data-count="${edge.count}"${status ? ` data-status="${status}"` : ""}${planAttr(edge)}`;
}

/**
 * @param {ViewEdge} edge
 * @param {Point | null} label
 * @param {string} look
 */
const countText = (edge, label, look) => (label ? `<text class="count" x="${n(label[0])}" y="${n(label[1])}" dy=".35em" text-anchor="middle"${look}>${edge.count}</text>` : "");

/**
 * @param {ViewEdge} edge
 * @param {Route} route
 * @param {boolean} weighted
 * @param {boolean} exporting
 * @param {(id: string) => string} nameOf
 * @param {string} marks
 */
function drawEdge(edge, route, weighted, exporting, nameOf, marks) {
  const width = weighted ? edgeWidth(edge.count, { against: edge.against, violation: edge.violation }) : 1;
  const g = edgeGeometry(route, width);
  const look = edgePaint(edge, exporting);
  const stroke = weighted || exporting ? ` stroke-width="${width.toFixed(2)}"` : "";
  const said = esc(describeEdge(edge, nameOf));
  // On screen the hover card says it, and a wider line under this one takes the pointer.
  const under = exporting ? `<title>${said}</title>` : `<path class="hit" d="${g.d}"/>`;
  return `<g class="${edgeClasses(edge, marks)}" ${edgeData(edge)} role="img" aria-label="${said}">${under}`
    + `<path class="line" d="${g.d}"${stroke}${look.line}/>`
    + (g.arrow ? `<polygon class="arrow" points="${g.arrow}"${look.arrow}/>` : "")
    + `${countText(edge, g.label, look.count)}${edge.removing ? strike(g.label, exporting) : ""}</g>`;
}

// Name and second line as render/dot.py's _label: packages at the top of the view
// show their module count, everything else its name only.
/** @param {ViewNode} node */
function labelLines(node) {
  if (node.kind !== "package" || node.parent !== null) return [node.name];
  const modules = node.module_count === 1 ? "1 module" : `${node.module_count} modules`;
  return [`${node.name}${node.tangled ? " ⟲" : ""}`, `(${modules})`];
}

/**
 * @param {ViewNode} node
 * @param {number} x0
 * @param {number} y0
 * @param {number} w
 * @param {number} h
 * @param {string} look
 */
function shape(node, x0, y0, w, h, look) {
  /** @type {(cls: string, x: number, y: number, width: number, height: number, r: number) => string} */
  const rect = (cls, x, y, width, height, r) => `<rect class="${cls}" x="${n(x)}" y="${n(y)}" width="${n(width)}" height="${n(height)}" rx="${r}"${look}/>`;
  if (node.kind !== "package") return rect("shape", x0, y0, w, h, 6);
  /** @param {number} cy */
  const tab = (cy) => rect("shape tab", x0 - 4, cy - 2.5, 8, 5, 1);
  return rect("shape", x0, y0, w, h, 2) + tab(y0 + h / 4) + tab(y0 + (3 * h) / 4);
}

/** @param {ViewNode} node */
function nodeClasses(node) {
  const zone = ["pain", "useless"].includes(node.zone) && `zone-${node.zone}`;
  return classes("node", node.kind, node.in_cycle && "cycle", node.tangled && "tangled", node.abstract && "abstract", zone, node.planned && "planned");
}

// The name, and under it a package's module count, centred on the box.
/**
 * @param {ViewNode} node
 * @param {Place} at
 * @param {Paint} look
 */
function nodeText(node, at, look) {
  const [name, sub] = labelLines(node);
  const italic = node.abstract ? ' font-style="italic"' : "";
  /** @type {(c: string, y: number, value: string, style: string) => string} */
  const text = (c, y, value, style) => `<text class="${c}" x="${n(at.x)}" y="${n(y)}" text-anchor="middle"${style}>${esc(value)}</text>`;
  if (!sub) return text("name", at.y + 4.9, name, italic + look.name);
  return text("name", at.y - 3.5, name, italic + look.name) + text("sub", at.y + 13.3, sub, look.sub);
}

/**
 * @param {ViewNode} node
 * @param {{ w: number, h: number }} box
 * @param {Place} at
 * @param {Paint} look
 * @param {boolean} exporting
 * @param {ViewEdge[]} edges
 */
function drawNode(node, box, at, look, exporting, edges) {
  const { w, h } = box;
  const x0 = at.x - w / 2, y0 = at.y - h / 2;
  const ring = exporting ? "" : `<rect class="ring" x="${n(x0 - 4)}" y="${n(y0 - 4)}" width="${n(w + 8)}" height="${n(h + 8)}" rx="8"/>`;
  return `<g class="${nodeClasses(node)}" data-id="${esc(node.id)}" data-kind="${node.kind}"${planAttr(node)} role="img" aria-label="${esc(describeNode(node, edges))}">`
    + `${ring}${shape(node, x0, y0, w, h, look.shape)}${nodeText(node, at, look)}</g>`;
}

/**
 * @param {Cluster} c
 * @param {boolean} exporting
 */
function drawCluster(c, exporting) {
  const look = exporting ? ` fill="none" stroke="${P["--pkg-stroke"]}"` : "";
  return `<g class="cluster"><rect x="${n(c.x)}" y="${n(c.y)}" width="${n(c.w)}" height="${n(c.h)}" rx="8"${look}/></g>`;
}

/** @type {Record<string, string>} */
const LEGEND_TITLES = { role: "Colour: role in this view", instability: "Colour: instability", zone: "Colour: zone" };

// Below an exported drawing: one swatch and name per class that has boxes.
/**
 * @param {View} view
 * @param {string} scheme
 * @param {Look["box"]} box
 */
function exportLegend(view, scheme, box) {
  const rows = scheme === "none" ? [] : legendRows(view, scheme).filter((r) => r.count);
  if (!rows.length) return { markup: "", height: 0 };
  const x = box.x + 8, top = box.y + box.h + 14;
  const items = rows.map((r, i) => {
    const y = top + 10 + i * 18;
    return `<rect x="${n(x)}" y="${n(y)}" width="14" height="10" rx="2" fill="${P[r.token]}" stroke="${P["--mod-stroke"]}"/>`
      + `<text x="${n(x + 22)}" y="${n(y + 9)}" fill="${P["--text"]}" font-size="12">${esc(r.name)}</text>`;
  });
  const title = `<text x="${n(x)}" y="${n(top)}" fill="${P["--muted"]}" font-size="12" font-weight="600">${LEGEND_TITLES[scheme]}</text>`;
  return { markup: `<g class="legend">${title}${items.join("")}</g>`, height: 28 + rows.length * 18 };
}

// Below an exported drawing that leaves lines out: how many, in small print.
/**
 * @param {View} view
 * @param {Set<string>} quiet
 * @param {Look["box"]} box
 */
function exportNote(view, quiet, box) {
  const left = view.edges.filter((e) => quiet.has(edgeKey(e.source, e.target))).length;
  if (!left) return { markup: "", height: 0 };
  const words = `${left} of ${view.edges.length} dependencies not drawn`;
  return { markup: `<text class="note" x="${n(box.x + 8)}" y="${n(box.y + box.h + 14)}" fill="${P["--muted"]}" font-size="11">${words}</text>`, height: 22 };
}

// A quiet line is hidden until asked for: a class on screen, so a focus can bring it back,
// and left out of an export.
/** @type {(key: string, look: Look) => string} */
const edgeMarks = (key, { quiet, open }) => classes(quiet.has(key) && "quiet", key === open && "selected");

/**
 * @param {View} view
 * @param {Look} look
 * @param {boolean} exporting
 */
function drawEdges(view, look, exporting) {
  const names = new Map(view.nodes.map((node) => [node.id, node.name]));
  /** @param {string} id */
  const nameOf = (id) => names.get(id) ?? shortName(id, view.project, view.separator);
  const keyed = view.edges.map((e) => /** @type {[ViewEdge, string]} */ ([e, edgeKey(e.source, e.target)]));
  const shown = keyed.filter(([, key]) => look.routes[key] && !(exporting && look.quiet.has(key)));
  return shown.map(([e, key]) => drawEdge(e, look.routes[key], look.weighted, exporting, nameOf, exporting ? "" : edgeMarks(key, look)));
}

/**
 * @param {View} view
 * @param {Layout} layout
 * @param {Look} look
 * @param {boolean} exporting
 */
function drawNodes(view, layout, { positions, scheme, palette }, exporting) {
  const keys = classOf(view, scheme);
  const paint = exporting ? exportPaint : screenPaint;
  return view.nodes.filter((node) => layout.nodes[node.id]).map((node) => {
    const size = layout.nodes[node.id];
    return drawNode(node, size, positions[node.id] || size, paint(node, scheme, keys.get(node.id), palette), exporting, view.edges);
  });
}

// A file of its own: a size, a font, a white page, and under the drawing how many lines
// it leaves out and the scheme's legend.
/**
 * @param {View} view
 * @param {Look} look
 * @param {string} drawing
 */
function standalone(view, { scheme, box, quiet }, drawing) {
  const note = exportNote(view, quiet, box);
  const legend = exportLegend(view, scheme, { ...box, h: box.h + note.height });
  const below = note.height + legend.height;
  const full = { ...box, w: Math.max(box.w, below ? 220 : 0), h: box.h + below };
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${n(full.x)} ${n(full.y)} ${n(full.w)} ${n(full.h)}" width="${n(full.w)}" height="${n(full.h)}" font-family="Helvetica, Arial, sans-serif">`
    + `<rect x="${n(full.x)}" y="${n(full.y)}" width="${n(full.w)}" height="${n(full.h)}" fill="#ffffff"/>${drawing}${note.markup}${legend.markup}</svg>`;
}

// `opts` says what differs from Graphviz's own drawing: `positions`, `routes`, `clusters`
// and `box` after boxes moved, `weighted` line widths, the colour `scheme` and the theme's
// `palette`, the edgeKeys of the `quiet` lines, the edgeKey of the line whose panel is
// `open`, and `mode: "export"` for a file that stands alone.
// A value left out, or null, keeps Graphviz's.
/**
 * @param {View} view
 * @param {Layout} layout
 * @param {{ [K in keyof Look]?: Look[K] | null }} [opts]
 */
export function drawSvg(view, layout, opts = {}) {
  const asLaidOut = { positions: {}, routes: layout.routes, clusters: layout.clusters, box: { x: 0, y: 0, w: layout.w, h: layout.h }, weighted: false, scheme: "none", palette: LIGHT, quiet: new Set() };
  const given = Object.fromEntries(Object.entries(opts).filter(([, value]) => value));
  const look = /** @type {Look} */ ({ ...asLaidOut, ...given });
  const exporting = opts.mode === "export";
  const { box } = look;
  const drawing = [
    ...look.clusters.map((c) => drawCluster(c, exporting)),
    ...drawEdges(view, look, exporting),
    ...drawNodes(view, layout, look, exporting),
  ].join("");
  if (exporting) return standalone(view, look, drawing);
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${n(box.x)} ${n(box.y)} ${n(box.w)} ${n(box.h)}">${drawing}</svg>`;
}
