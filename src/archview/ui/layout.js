// Graphviz lays out every view: it places the boxes by the main lines alone, then routes
// every line around them. This reads its JSON output into plain data the viewer draws
// from: box centres and sizes, cluster frames, and edge splines. Everything is in points,
// with y pointing down from the top-left of the drawing.

/** @import { View, ViewEdge } from "./types" */

export const edgeKey = (source, target) => `${source}>${target}`;

const inches = (value) => Number.parseFloat(value) * 72;

function flipper(height) {
  return (text) => {
    const [x, y] = text.split(",").map(Number);
    return [x, height - y];
  };
}

// A place 9 pt beside the spline, `part` of the way along it: to the left of travel, or
// to the right when `side` is -1. A line's count goes halfway along on the left, unless a
// box is there. Graphviz places none, because the DOT it gets has no edge labels.
function labelAt(points, part = 0.5, side = 1) {
  const segments = (points.length - 1) / 3;
  if (segments < 1) return null;
  const s = segments * part, i = Math.min(Math.floor(s), segments - 1), t = s - i;
  const [p0, p1, p2, p3] = points.slice(i * 3, i * 3 + 4);
  const u = 1 - t;
  const at = (k) => u ** 3 * p0[k] + 3 * u * u * t * p1[k] + 3 * u * t * t * p2[k] + t ** 3 * p3[k];
  const slope = (k) => 3 * (u * u * (p1[k] - p0[k]) + 2 * u * t * (p2[k] - p1[k]) + t * t * (p3[k] - p2[k]));
  const len = Math.hypot(slope(0), slope(1)) || 1;
  return [at(0) + (slope(1) / len) * 9 * side, at(1) - (slope(0) / len) * 9 * side];
}

function parseRoute(edge, point) {
  const points = [];
  let tip = null;
  for (const item of edge.pos.split(" ")) {
    if (item.startsWith("e,")) tip = point(item.slice(2));
    else if (!item.startsWith("s,")) points.push(point(item));
  }
  return { points, tip, label: labelAt(points) };
}

function membersBox(members, nodes) {
  const boxes = members.map((id) => nodes[id]);
  return {
    left: Math.min(...boxes.map((n) => n.x - n.w / 2)),
    top: Math.min(...boxes.map((n) => n.y - n.h / 2)),
    right: Math.max(...boxes.map((n) => n.x + n.w / 2)),
    bottom: Math.max(...boxes.map((n) => n.y + n.h / 2)),
  };
}

function parseCluster(object, names, nodes, height) {
  const [x1, y1, x2, y2] = object.bb.split(",").map(Number);
  const frame = { x: x1, y: height - y2, w: x2 - x1, h: y2 - y1 };
  const members = (object.nodes || []).map((gvid) => names[gvid]).filter((id) => id in nodes);
  const inside = members.length ? membersBox(members, nodes) : { left: frame.x, top: frame.y, right: frame.x + frame.w, bottom: frame.y + frame.h };
  const pad = { l: inside.left - frame.x, t: inside.top - frame.y, r: frame.x + frame.w - inside.right, b: frame.y + frame.h - inside.bottom };
  return { id: object.name, members, ...frame, pad };
}

export function parseLayout(json) {
  const [, , w, h] = json.bb.split(",").map(Number);
  const point = flipper(h);
  const objects = json.objects || [];
  const names = Object.fromEntries(objects.map((o) => [o._gvid, o.name]));
  const nodes = {};
  for (const o of objects) {
    if (!o.pos) continue;
    const [x, y] = point(o.pos);
    nodes[o.name] = { x, y, w: inches(o.width), h: inches(o.height) };
  }
  const clusters = objects
    .filter((o) => !o.pos && o.bb && o.name.startsWith("cluster"))
    .map((o) => parseCluster(o, names, nodes, h));
  const routes = {};
  for (const e of json.edges || []) routes[edgeKey(names[e.tail], names[e.head])] = parseRoute(e, point);
  return { w, h, nodes, clusters, routes };
}

// ---------- routing the lines around the boxes ----------

// Graphviz routes every line around the boxes in about 230 ms at 100 boxes and 300
// lines, and 4.9 s at 300 boxes (Node, viz 3.30.0). Past this many boxes the lines keep
// the route they had, and the ones without one, or with a box that moved, are straight.
export const REROUTE_LIMIT = 100;

const at = (layout, positions, id) => positions[id] || layout.nodes[id];
const boxAt = (layout, positions, id) => ({ ...layout.nodes[id], ...positions[id] });
// In a DOT quoted string only the double quote is escaped; a backslash stays as it is.
const quote = (id) => `"${String(id).replace(/"/g, '\\"')}"`;

/** @param {ViewEdge[]} edges */
export function pinnedDot(layout, positions, edges) {
  const lines = ['digraph "pinned" {', '  splines=true; overlap=true; inputscale=72; esep="+4";', '  node [shape=box fixedsize=true label=""];'];
  for (const [id, box] of Object.entries(layout.nodes)) {
    const p = at(layout, positions, id);
    lines.push(`  ${quote(id)} [pos="${p.x},${layout.h - p.y}!" width=${box.w / 72} height=${box.h / 72}];`);
  }
  for (const e of edges) lines.push(`  ${quote(e.source)} -> ${quote(e.target)};`);
  lines.push("}");
  return lines.join("\n");
}

const shifted = (route, dx, dy) => {
  const shift = (p) => p && [p[0] + dx, p[1] + dy];
  return { points: route.points.map(shift), tip: shift(route.tip), label: shift(route.label) };
};

/** @param {ViewEdge[]} edges */
const keysOf = (edges) => new Set(edges.map((e) => edgeKey(e.source, e.target)));

// From one point to another: the unit vector, and [0, 0] between equal points.
function heading([x1, y1], [x2, y2]) {
  const len = Math.hypot(x2 - x1, y2 - y1) || 1;
  return [(x2 - x1) / len, (y2 - y1) / len];
}

// How far a point is outside a box; negative inside it.
const outside = (box, [x, y]) => Math.max(Math.abs(x - box.x) - box.w / 2, Math.abs(y - box.y) - box.h / 2);

// Where a line through `point`, heading for a box along `dir`, gets to `gap` from its
// border: the nearest corner when it passes the box by.
function reach(box, gap, point, dir) {
  const centre = [box.x, box.y], half = [box.w / 2 + gap, box.h / 2 + gap];
  const spans = [0, 1].map((k) => {
    const along = dir[k] || 1e-9;
    const ends = [-half[k], half[k]].map((edge) => (centre[k] + edge - point[k]) / along);
    return [Math.min(...ends), Math.max(...ends)];
  });
  const enter = Math.max(spans[0][0], spans[1][0]);
  if (enter <= Math.min(spans[0][1], spans[1][1])) return [point[0] + dir[0] * enter, point[1] + dir[1] * enter];
  /** @type {(corner: number[]) => number} */
  const off = ([x, y]) => Math.abs((x - point[0]) * dir[1] - (y - point[1]) * dir[0]);
  const corners = [[-1, -1], [1, -1], [-1, 1], [1, 1]].map(([i, j]) => [centre[0] + i * half[0], centre[1] + j * half[1]]);
  return corners.reduce((best, corner) => (off(corner) < off(best) ? corner : best));
}

// How far the end of `path` has to slide along its own direction to be `gap` from `box`.
function slide(box, gap, path) {
  const end = path.at(-1);
  const before = path.findLast((p) => p[0] !== end[0] || p[1] !== end[1]) ?? end;
  const [x, y] = reach(box, gap, end, heading(before, end));
  return [x - end[0], y - end[1]];
}

/** @type {(point: number[], by: number[]) => number[]} */
const add = ([x, y], [dx, dy]) => [x + dx, y + dy];

// Two boxes that import each other have a line each way, and both would take the same
// path. Each moves 5 pt to its own left: they travel in opposite directions, so that
// leaves them 10 pt apart. On a slanted line that takes the ends off the boxes `from` and
// `to`, so each end, with the handle or arrow beside it, slides back to as far from its
// box as it was. `keys` holds the edgeKey of every line of the view.
export function besideItsReverse(keys, { source, target }, route, from, to) {
  if (!keys.has(edgeKey(target, source))) return route;
  const { points, tip, label } = route;
  const path = tip ? [...points, tip] : points;
  const [ux, uy] = heading(path[0], path.at(-1));
  const step = [uy * 5, -ux * 5];
  const beside = path.map((p) => add(p, step));
  const atStart = slide(from, outside(from, path[0]), [...beside].reverse());
  const atEnd = slide(to, outside(to, path.at(-1)), beside);
  const moved = beside.map((p, i) => (i < 2 ? add(p, atStart) : i < points.length - 2 ? p : add(p, atEnd)));
  return { points: moved.slice(0, points.length), tip: tip && moved.at(-1), label: label && add(label, step) };
}

// Where else the count of a line can go, the best first: the other side of the line at
// the same point, then both sides at other points, from the middle outwards.
function otherPlaces(points, [x, y]) {
  const [left, right] = [labelAt(points), labelAt(points, 0.5, -1)];
  const places = [[x - left[0] + right[0], y - left[1] + right[1]]];
  for (let step = 1; step < 10; step += 1) {
    for (const part of [0.5 - step / 20, 0.5 + step / 20]) places.push(labelAt(points, part), labelAt(points, part, -1));
  }
  return places;
}

// The room a count takes, as a box: 10 pt type centred on its place, about 6 pt a digit.
const countBox = (count, [x, y]) => ({ x, y, w: String(count).length * 6, h: 10 });
const overlap = (a, b) => Math.abs(a.x - b.x) < (a.w + b.w) / 2 && Math.abs(a.y - b.y) < (a.h + b.h) / 2;

// The route with its count where it touches no box and none of `counts`, the room of the
// counts placed before it. When every place is taken, a place that only a count takes is
// better than one under a box: boxes are drawn over lines. When boxes take them all it
// stays where it was. `home` keeps its first place, for when what is in the way is gone.
export function clearOfBoxes(route, count, boxes, counts = []) {
  const home = route.home ?? route.label;
  if (!home) return route;
  const clearOf = (others) => (place) => !others.some((other) => overlap(countBox(count, place), other));
  const free = clearOf([...boxes, ...counts]);
  const places = free(home) ? [home] : [home, ...otherPlaces(route.points, home)];
  const label = places.find(free) ?? places.find(clearOf(boxes)) ?? home;
  return label === route.label ? route : { ...route, label, home };
}

// neato keeps the pinned boxes in place relative to each other but moves the whole
// drawing so its corner is at the origin; put it back by one box's offset.
/** @param {ViewEdge[]} edges */
export function rerouteLayout(viz, layout, positions, edges) {
  const result = viz.render(pinnedDot(layout, positions, edges), { engine: "neato", format: "json" });
  if (result.status !== "success") throw new Error(result.errors.map((e) => e.message).join("; "));
  const out = parseLayout(JSON.parse(result.output));
  const [first] = Object.keys(layout.nodes);
  if (!first) return out;
  const want = at(layout, positions, first);
  const [dx, dy] = [want.x - out.nodes[first].x, want.y - out.nodes[first].y];
  for (const n of Object.values(out.nodes)) {
    n.x += dx;
    n.y += dy;
  }
  const keys = keysOf(edges);
  for (const e of edges) {
    const key = edgeKey(e.source, e.target);
    const [from, to] = [boxAt(layout, positions, e.source), boxAt(layout, positions, e.target)];
    out.routes[key] = besideItsReverse(keys, e, shifted(out.routes[key], dx, dy), from, to);
  }
  return out;
}

/** @param {ViewEdge[]} edges */
export const reroute = (viz, layout, positions, edges) => rerouteLayout(viz, layout, positions, edges).routes;

// From border to border, as one cubic with its handles on its ends; the tip stops 1 pt
// short of the target and the arrow is 10 pt long.
export function straightRoute(a, boxA, b, boxB) {
  const len = Math.hypot(b.x - a.x, b.y - a.y);
  const [ux, uy] = len ? [(b.x - a.x) / len, (b.y - a.y) / len] : [1, 0];
  const exit = (box) => Math.min(box.w / 2 / Math.max(Math.abs(ux), 1e-9), box.h / 2 / Math.max(Math.abs(uy), 1e-9)) + 1;
  const start = [a.x + ux * exit(boxA), a.y + uy * exit(boxA)];
  const tip = [b.x - ux * exit(boxB), b.y - uy * exit(boxB)];
  const base = [tip[0] - ux * 10, tip[1] - uy * 10];
  const label = [(start[0] + tip[0]) / 2 + uy * 9, (start[1] + tip[1]) / 2 - ux * 9];
  return { points: [start, start, base, base], tip, label };
}

// A line drawn straight between its boxes, beside its reverse when there is one.
export function straightLine(layout, positions, keys, edge) {
  const [a, b] = [boxAt(layout, positions, edge.source), boxAt(layout, positions, edge.target)];
  return besideItsReverse(keys, edge, straightRoute(a, a, b, b), a, b);
}

// Around the boxes where they are now. In a view past the limit, or when Graphviz fails,
// a line keeps its route in `previous`, and is straight when it has none or one of its
// boxes is in `moved`.
function routed(viz, layout, positions, lines, previous, moved) {
  if (Object.keys(layout.nodes).length <= REROUTE_LIMIT) {
    try {
      return reroute(viz, layout, positions, lines);
    } catch (error) {
      console.warn("archview: the lines could not be routed, so some are straight.", error);
    }
  }
  const keys = keysOf(lines);
  return Object.fromEntries(lines.map((e) => {
    const key = edgeKey(e.source, e.target);
    const kept = key in previous && !moved.has(e.source) && !moved.has(e.target);
    return [key, kept ? previous[key] : straightLine(layout, positions, keys, e)];
  }));
}

// A line the plan adds or takes out, or that holds an import it does.
/** @param {ViewEdge} edge */
const inPlan = (edge) => [edge, ...edge.imports].some((item) => item.planned || item.removing);

// Never hidden, however many lines the view has (lines.js).
/** @param {ViewEdge} edge */
export const alwaysDrawn = (edge) => edge.main || edge.against || edge.violation || inPlan(edge);

export const boxesAt = (layout, positions) => Object.keys(layout.nodes).map((id) => boxAt(layout, positions, id));

// Every line of a view, with its count clear of the boxes and of the other counts. The
// lines that are always drawn place theirs first, each group in the view's order, so the
// count of a hidden line never moves one that shows. A line whose box is not in the
// layout is left out.
/** @param {ViewEdge[]} edges */
export function routesAfterMove(viz, layout, positions, edges, previous, moved) {
  const lines = edges.filter((e) => e.source in layout.nodes && e.target in layout.nodes);
  if (!lines.length) return {};
  const routes = routed(viz, layout, positions, lines, previous, moved);
  const boxes = boxesAt(layout, positions), counts = [], placed = {};
  for (const e of [...lines.filter(alwaysDrawn), ...lines.filter((e) => !alwaysDrawn(e))]) {
    const key = edgeKey(e.source, e.target);
    placed[key] = clearOfBoxes(routes[key], e.count, boxes, counts);
    if (placed[key].label) counts.push(countBox(e.count, placed[key].label));
  }
  return placed;
}

// Lay a view out: its boxes where the main lines put them, and a route for every line.
/** @param {View} view */
export function layoutView(viz, view) {
  const layout = parseLayout(viz.renderJSON(view.dot));
  const keys = keysOf(view.edges);
  for (const e of view.edges) {
    const key = edgeKey(e.source, e.target);
    if (key in layout.routes) layout.routes[key] = besideItsReverse(keys, e, layout.routes[key], layout.nodes[e.source], layout.nodes[e.target]);
  }
  return { ...layout, routes: routesAfterMove(viz, layout, {}, view.edges, layout.routes, new Set()) };
}

export function clusterFrames(layout, positions) {
  return layout.clusters.map((c) => {
    if (!c.members.length) return c;
    const boxes = c.members.map((id) => ({ ...layout.nodes[id], ...at(layout, positions, id) }));
    const inside = membersBox(c.members, Object.fromEntries(c.members.map((id, i) => [id, boxes[i]])));
    const x = inside.left - c.pad.l, y = inside.top - c.pad.t;
    return { ...c, x, y, w: inside.right + c.pad.r - x, h: inside.bottom + c.pad.b - y };
  });
}

// The drawing's box: Graphviz's own and 4 pt around it, as in its SVG, grown to hold
// every box, line and frame where it is now.
export function extent(layout, positions, routes, clusters) {
  let [left, top, right, bottom] = [0, 0, layout.w, layout.h];
  const hold = (x, y) => {
    [left, top] = [Math.min(left, x), Math.min(top, y)];
    [right, bottom] = [Math.max(right, x), Math.max(bottom, y)];
  };
  for (const [id, box] of Object.entries(layout.nodes)) {
    const p = at(layout, positions, id);
    hold(p.x - box.w / 2, p.y - box.h / 2);
    hold(p.x + box.w / 2, p.y + box.h / 2);
  }
  for (const r of Object.values(routes)) for (const p of [...r.points, r.tip, r.label]) if (p) hold(...p);
  for (const c of clusters) {
    hold(c.x, c.y);
    hold(c.x + c.w, c.y + c.h);
  }
  return { x: left - 4, y: top - 4, w: right - left + 8, h: bottom - top + 8 };
}
