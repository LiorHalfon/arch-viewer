// Builds the diagram's SVG from a view payload and a Graphviz layout (layout.js).
// The markup keeps the DOM contract the rest of the viewer relies on: one
// `g.node[data-id]` per box and one `g.edge[data-source][data-target]` per edge.

import { classOf, fillToken, inkFor, legendRows, LIGHT } from "./colour.js";
import { describeEdge, describeNode, edgeStatus, planMark } from "./describe.js";
import { edgeKey } from "./layout.js";
import { shortName } from "./text.js";

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const n = (v) => Number(v.toFixed(2));
const pt = ([x, y]) => `${n(x)},${n(y)}`;
const classes = (...names) => names.filter(Boolean).join(" ");
const planAttr = (item) => (planMark(item) ? ` data-plan="${planMark(item)}"` : "");

// Width in pixels at zoom 1: 1 for one import, about 4.6 for 94, never above 6.
// Lines against the flow and rule-break lines stay at least 2 wide.
export function edgeWidth(count, { against = false, violation = false } = {}) {
  const width = Math.min(6, 1 + Math.log2(Math.max(1, count)) / 1.8);
  return against || violation ? Math.max(2, width) : width;
}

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
    arrow = [route.tip, [base[0] + px, base[1] + py], [base[0] - px, base[1] - py]].map(pt).join(" ");
  }
  return { d, arrow, label: route.label };
}

// On screen app.css styles the drawing; an export writes the same light colours into
// each element, so the file needs no stylesheet.
const P = LIGHT;

// A planned line is purple unless it goes up against the flow or breaks a rule, which keep their
// colour so the problem shows; a line the plan removes is faded and struck through.
function edgePaint(edge, exporting) {
  if (!exporting) return { line: "", arrow: "", count: "" };
  if (edge.removing) {
    const grey = P["--removing"];
    return {
      line: ` fill="none" stroke="${grey}" stroke-dasharray="3 4"`,
      arrow: ` fill="${grey}" stroke="${grey}" stroke-width="1"`,
      count: ` fill="${grey}" font-size="10" text-decoration="line-through" stroke="${P["--bg"]}" stroke-width="3" stroke-linejoin="round" paint-order="stroke"`,
    };
  }
  const purple = edge.planned && !edge.against && !edge.violation;
  const colour = edge.against ? P["--danger"] : edge.violation ? P["--violation"] : purple ? P["--planned"] : P["--edge"];
  const dash = edge.violation || purple ? ' stroke-dasharray="6 4"' : edge.type_checking ? ' stroke-dasharray="2 3"' : "";
  const countFill = edge.against ? P["--danger"] : edge.violation ? P["--violation"] : P["--muted"];
  return {
    line: ` fill="none" stroke="${colour}"${dash}`,
    arrow: ` fill="${edge.abstract ? P["--surface"] : colour}" stroke="${colour}" stroke-width="1"`,
    count: ` fill="${countFill}" font-size="10"${edge.violation ? ' font-weight="600"' : ""} stroke="${P["--bg"]}" stroke-width="3" stroke-linejoin="round" paint-order="stroke"`,
  };
}

// Two short strokes across a removed line, at its count: a strike, readable in grey.
function strike(label) {
  if (!label) return "";
  const [x, y] = label;
  return `<path class="strike" d="M${n(x - 9)},${n(y + 5)}L${n(x - 3)},${n(y - 5)}M${n(x + 3)},${n(y + 5)}L${n(x + 9)},${n(y - 5)}"/>`;
}

// `marks` are the classes of the page's own state: a quiet line, the open line.
function drawEdge(edge, route, weighted, exporting, nameOf, marks) {
  const live = !edge.removing;
  const cls = classes("edge", live && edge.in_cycle && "cycle", live && edge.against && "against", live && edge.violation && "violation", live && !edge.violation && edge.type_checking && "typing", edge.abstract && "abstract", edge.planned && "planned", edge.removing && "removing", marks);
  const width = weighted ? edgeWidth(edge.count, { against: edge.against, violation: edge.violation }) : 1;
  const g = edgeGeometry(route, width);
  const look = edgePaint(edge, exporting);
  const stroke = weighted || exporting ? ` stroke-width="${width.toFixed(2)}"` : "";
  const label = g.label ? `<text class="count" x="${n(g.label[0])}" y="${n(g.label[1])}" dy=".35em" text-anchor="middle"${look.count}>${edge.count}</text>` : "";
  const said = esc(describeEdge(edge, nameOf));
  const status = edgeStatus(edge);
  const struck = edge.removing ? strike(g.label).replace("/>", exporting ? ` stroke="${P["--removing"]}" stroke-width="1.5"/>` : "/>") : "";
  return `<g class="${cls}" data-source="${esc(edge.source)}" data-target="${esc(edge.target)}" data-count="${edge.count}"`
    + `${status ? ` data-status="${status}"` : ""}${planAttr(edge)} role="img" aria-label="${said}">`
    + (exporting ? `<title>${said}</title>` : "")  // on screen the hover card says it
    + (exporting ? "" : `<path class="hit" d="${g.d}"/>`)
    + `<path class="line" d="${g.d}"${stroke}${look.line}/>`
    + (g.arrow ? `<polygon class="arrow" points="${g.arrow}"${look.arrow}/>` : "")
    + `${label}${struck}</g>`;
}

// Name and second line as render/dot.py's _label: packages at the top of the view
// show their module count, everything else its name only.
function labelLines(node) {
  if (node.kind !== "package" || node.parent !== null) return [node.name];
  const modules = node.module_count === 1 ? "1 module" : `${node.module_count} modules`;
  return [`${node.name}${node.tangled ? " ⟲" : ""}`, `(${modules})`];
}

function shape(node, x0, y0, w, h, look) {
  const rect = (cls, x, y, width, height, r) => `<rect class="${cls}" x="${n(x)}" y="${n(y)}" width="${n(width)}" height="${n(height)}" rx="${r}"${look}/>`;
  if (node.kind !== "package") return rect("shape", x0, y0, w, h, 6);
  const tab = (cy) => rect("shape tab", x0 - 4, cy - 2.5, 8, 5, 1);
  return rect("shape", x0, y0, w, h, 2) + tab(y0 + h / 4) + tab(y0 + (3 * h) / 4);
}

// On screen: the scheme's fill and the label ink that reads on it, as inline styles
// over the stylesheet; under "none" the stylesheet's own fills apply. A red name
// (cycle) keeps its colour and gets a halo it can be read against on any fill.
function screenPaint(node, scheme, key, palette) {
  const token = scheme === "none" || node.planned ? null : fillToken(node, scheme, key);
  if (!token) return { shape: "", name: "", sub: "" };
  const ink = inkFor(palette[token] || LIGHT[token]);
  const halo = inkFor(palette["--danger"] || LIGHT["--danger"]);
  return {
    shape: ` style="fill:var(${token})"`,
    name: node.in_cycle || node.tangled
      ? ` style="stroke:${halo};stroke-width:3px;stroke-linejoin:round;paint-order:stroke"`
      : ` style="fill:${ink}"`,
    sub: ` style="fill:${ink};fill-opacity:.75"`,
  };
}

// In an export: everything app.css would have set, in light colours.
function exportPaint(node, scheme, key) {
  const external = node.kind === "external";
  const token = fillToken(node, scheme, key);
  const fill = external ? "none" : P[token];
  const stroke = external ? P["--mod-stroke"] : node.abstract ? P["--abs-stroke"] : node.in_cycle ? P["--danger"] : node.kind === "package" ? P["--pkg-stroke"] : P["--mod-stroke"];
  const width = node.kind === "module" ? 2 : 1;
  const plain = scheme === "none" || external;
  const ink = plain ? P[external ? "--muted" : "--text"] : inkFor(fill);
  const red = node.in_cycle || node.tangled;
  const halo = red && !plain ? ` stroke="${inkFor(P["--danger"])}" stroke-width="3" stroke-linejoin="round" paint-order="stroke"` : "";
  if (node.planned) {  // purple and dashed, whatever the scheme: it is not built yet
    return {
      shape: ` fill="${P["--planned-fill"]}" stroke="${P["--planned"]}" stroke-width="2" stroke-dasharray="5 4"`,
      name: ` fill="${P["--planned"]}" font-size="14" font-weight="600"`,
      sub: ` fill="${P["--planned"]}" fill-opacity=".75" font-size="14"`,
    };
  }
  return {
    shape: ` fill="${fill}" stroke="${stroke}" stroke-width="${width}"${external ? ' stroke-dasharray="4 3"' : ""}`,
    name: ` fill="${red ? P["--danger"] : ink}" font-size="14"${red ? ' font-weight="600"' : ""}${halo}`,
    sub: plain ? ` fill="${P["--muted"]}" font-size="14"` : ` fill="${ink}" fill-opacity=".75" font-size="14"`,
  };
}

function drawNode(node, box, at, look, exporting, edges) {
  const { w, h } = box;
  const x0 = at.x - w / 2, y0 = at.y - h / 2;
  const zone = (node.zone === "pain" || node.zone === "useless") && `zone-${node.zone}`;
  const cls = classes("node", node.kind, node.in_cycle && "cycle", node.tangled && "tangled", node.abstract && "abstract", zone, node.planned && "planned");
  const [name, sub] = labelLines(node);
  const italic = (c) => (c === "name" && node.abstract ? ' font-style="italic"' : "");
  const text = (c, y, value) => `<text class="${c}" x="${n(at.x)}" y="${n(y)}" text-anchor="middle"${italic(c)}${look[c]}>${esc(value)}</text>`;
  const words = sub ? text("name", at.y - 3.5, name) + text("sub", at.y + 13.3, sub) : text("name", at.y + 4.9, name);
  const ring = exporting ? "" : `<rect class="ring" x="${n(x0 - 4)}" y="${n(y0 - 4)}" width="${n(w + 8)}" height="${n(h + 8)}" rx="8"/>`;
  return `<g class="${cls}" data-id="${esc(node.id)}" data-kind="${node.kind}"${planAttr(node)} role="img" aria-label="${esc(describeNode(node, edges))}">${ring}${shape(node, x0, y0, w, h, look.shape)}${words}</g>`;
}

function drawCluster(c, exporting) {
  const look = exporting ? ` fill="none" stroke="${P["--pkg-stroke"]}"` : "";
  return `<g class="cluster"><rect x="${n(c.x)}" y="${n(c.y)}" width="${n(c.w)}" height="${n(c.h)}" rx="8"${look}/></g>`;
}

const LEGEND_TITLES = { role: "Colour: role in this view", instability: "Colour: instability", zone: "Colour: zone" };

// Below an exported drawing: one swatch and name per class that has boxes.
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
function exportNote(view, quiet, box) {
  const left = view.edges.filter((e) => quiet.has(edgeKey(e.source, e.target))).length;
  if (!left) return { markup: "", height: 0 };
  const words = `${left} of ${view.edges.length} dependencies not drawn`;
  return { markup: `<text class="note" x="${n(box.x + 8)}" y="${n(box.y + box.h + 14)}" fill="${P["--muted"]}" font-size="11">${words}</text>`, height: 22 };
}

// `quiet` holds the edgeKeys of the lines hidden until asked for: a class on screen, so a
// focus can bring them back, and left out of an export. `open` is the edgeKey of the line
// whose panel is open.
export function drawSvg(view, layout, opts = {}) {
  const positions = opts.positions || {};
  const routes = opts.routes || layout.routes;
  const clusters = opts.clusters || layout.clusters;
  const box = opts.box || { x: 0, y: 0, w: layout.w, h: layout.h };
  const exporting = opts.mode === "export";
  const quiet = opts.quiet || new Set();
  const parts = clusters.map((c) => drawCluster(c, exporting));
  const names = new Map(view.nodes.map((node) => [node.id, node.name]));
  const nameOf = (id) => names.get(id) ?? shortName(id, view.project, view.separator);
  for (const e of view.edges) {
    const key = edgeKey(e.source, e.target);
    const route = routes[key];
    if (!route || (exporting && quiet.has(key))) continue;
    const marks = exporting ? "" : classes(quiet.has(key) && "quiet", key === opts.open && "selected");
    parts.push(drawEdge(e, route, opts.weighted, exporting, nameOf, marks));
  }
  const scheme = opts.scheme || "none";
  const keys = classOf(view, scheme);
  const palette = opts.palette || LIGHT;
  for (const node of view.nodes) {
    const size = layout.nodes[node.id];
    if (!size) continue;
    const key = keys.get(node.id);
    const look = exporting ? exportPaint(node, scheme, key) : screenPaint(node, scheme, key, palette);
    parts.push(drawNode(node, size, positions[node.id] || size, look, exporting, view.edges));
  }
  if (!exporting) return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${n(box.x)} ${n(box.y)} ${n(box.w)} ${n(box.h)}">${parts.join("")}</svg>`;
  const note = exportNote(view, quiet, box);
  const legend = exportLegend(view, scheme, { ...box, h: box.h + note.height });
  const below = note.height + legend.height;
  const full = { ...box, w: Math.max(box.w, below ? 220 : 0), h: box.h + below };
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${n(full.x)} ${n(full.y)} ${n(full.w)} ${n(full.h)}" width="${n(full.w)}" height="${n(full.h)}" font-family="Helvetica, Arial, sans-serif">`
    + `<rect x="${n(full.x)}" y="${n(full.y)}" width="${n(full.w)}" height="${n(full.h)}" fill="#ffffff"/>${parts.join("")}${note.markup}${legend.markup}</svg>`;
}
