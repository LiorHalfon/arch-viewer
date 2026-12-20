// Graphviz lays out every view: it places the boxes by the main lines alone, then routes
// every line around them. This reads its JSON output into plain data the viewer draws
// from: box centres and sizes, cluster frames, and edge splines. Everything is in points,
// with y pointing down from the top-left of the drawing.

export const edgeKey = (source, target) => `${source}>${target}`;

const inches = (value) => Number.parseFloat(value) * 72;

function flipper(height) {
  return (text) => {
    const [x, y] = text.split(",").map(Number);
    return [x, height - y];
  };
}

// Halfway along the spline, 9 pt to the left of travel: where a line's count goes.
// Graphviz places none, because the DOT it gets has no edge labels.
function labelAt(points) {
  const segments = (points.length - 1) / 3;
  if (segments < 1) return null;
  const s = segments / 2, i = Math.min(Math.floor(s), segments - 1), t = s - i;
  const [p0, p1, p2, p3] = points.slice(i * 3, i * 3 + 4);
  const u = 1 - t;
  const at = (k) => u ** 3 * p0[k] + 3 * u * u * t * p1[k] + 3 * u * t * t * p2[k] + t ** 3 * p3[k];
  const slope = (k) => 3 * (u * u * (p1[k] - p0[k]) + 2 * u * t * (p2[k] - p1[k]) + t * t * (p3[k] - p2[k]));
  const len = Math.hypot(slope(0), slope(1)) || 1;
  return [at(0) + (slope(1) / len) * 9, at(1) - (slope(0) / len) * 9];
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
// In a DOT quoted string only the double quote is escaped; a backslash stays as it is.
const quote = (id) => `"${String(id).replace(/"/g, '\\"')}"`;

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

const keysOf = (edges) => new Set(edges.map((e) => edgeKey(e.source, e.target)));

// Two boxes that import each other have a line each way, and both would take the same
// path. Each moves 5 pt to its own left: they travel in opposite directions, so that
// leaves them 10 pt apart. `keys` holds the edgeKey of every line of the view.
export function besideItsReverse(keys, { source, target }, route) {
  if (!keys.has(edgeKey(target, source))) return route;
  const [x, y] = route.points[0];
  const [tipX, tipY] = route.tip ?? route.points.at(-1);
  const len = Math.hypot(tipX - x, tipY - y) || 1;
  return shifted(route, ((tipY - y) / len) * 5, (-(tipX - x) / len) * 5);
}

// neato keeps the pinned boxes in place relative to each other but moves the whole
// drawing so its corner is at the origin; put it back by one box's offset.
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
    out.routes[key] = besideItsReverse(keys, e, shifted(out.routes[key], dx, dy));
  }
  return out;
}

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

// Every line, around the boxes where they are now. In a view past the limit, or when
// Graphviz fails, a line keeps its route in `previous`, and is straight when it has none
// or one of its boxes is in `moved`. A line whose box is not in the layout is left out.
export function routesAfterMove(viz, layout, positions, edges, previous, moved) {
  const lines = edges.filter((e) => e.source in layout.nodes && e.target in layout.nodes);
  if (!lines.length) return {};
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
    if (key in previous && !moved.has(e.source) && !moved.has(e.target)) return [key, previous[key]];
    const [a, b] = [at(layout, positions, e.source), at(layout, positions, e.target)];
    return [key, besideItsReverse(keys, e, straightRoute(a, layout.nodes[e.source], b, layout.nodes[e.target]))];
  }));
}

// Lay a view out: its boxes where the main lines put them, and a route for every line.
export function layoutView(viz, view) {
  const layout = parseLayout(viz.renderJSON(view.dot));
  const keys = keysOf(view.edges);
  for (const e of view.edges) {
    const key = edgeKey(e.source, e.target);
    if (key in layout.routes) layout.routes[key] = besideItsReverse(keys, e, layout.routes[key]);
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
