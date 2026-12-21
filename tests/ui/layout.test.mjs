import assert from "node:assert/strict";
import { test } from "node:test";

import {
  besideItsReverse, clearOfBoxes, clusterFrames, edgeKey, extent, layoutView, parseLayout, REROUTE_LIMIT, reroute, rerouteLayout,
  routesAfterMove, straightLine, straightRoute,
} from "../../src/archview/ui/layout.js";
import { edge, loadViz, node, sampleView } from "./support.mjs";

const near = (a, b, tol = 0.1) => assert.ok(Math.abs(a - b) <= tol, `${a} is not within ${tol} of ${b}`);
const distance = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1]);

// The real Graphviz, except that `route` answers when the lines are routed.
const vizRouting = (viz, route) => ({
  renderJSON: (dot) => viz.renderJSON(dot),
  render: (dot, options) => (options.engine === "neato" ? route(dot, options) : viz.render(dot, options)),
});
const failing = (viz) => vizRouting(viz, () => ({ status: "failure", errors: [] }));
// The real Graphviz, counting in `routed` how often the lines are routed. A stub that
// throws would prove nothing: the page catches it and draws the lines all the same.
function counting(viz) {
  const counted = { routed: 0, ...vizRouting(viz, (dot, options) => { counted.routed += 1; return viz.render(dot, options); }) };
  return counted;
}

test("boxes are flipped to screen coordinates and sized in points", async () => {
  const l = layoutView(await loadViz(), sampleView());
  assert.deepEqual([l.w, l.h], [212, 135.2]);
  near(l.nodes.core.x, 61);
  near(l.nodes.core.y, 98.4);
  near(l.nodes.core.w, 89.9);
  near(l.nodes.app.y, 20.8);
});

test("a cluster knows its frame, members and margin", async () => {
  const [c] = layoutView(await loadViz(), sampleView()).clusters;
  assert.equal(c.id, "cluster_core");
  assert.deepEqual([...c.members].sort(), ["core", "core.api"]);
  near(c.x, 8);
  near(c.y, 69.6);
  near(c.w, 196);
  near(c.pad.l, 8);
  near(c.pad.b, 8);
});

test("every edge has a route with its arrow tip and label", async () => {
  const r = layoutView(await loadViz(), sampleView()).routes[edgeKey("app", "core.api")];
  assert.equal(r.points.length % 3, 1);
  near(r.tip[0], 156.3);
  near(r.tip[1], 80.1);
  near(r.label[0], 147);
  near(r.label[1], 51);
});

const SAMPLE_EDGES = [edge("app", "core.api", 1), edge("app", "core", 1)];
const positionsOf = (layout) => Object.fromEntries(Object.entries(layout.nodes).map(([id, n]) => [id, { x: n.x, y: n.y }]));

test("a pinned re-route keeps every box where it was put", async () => {
  const viz = await loadViz();
  const layout = layoutView(viz, sampleView());
  const positions = positionsOf(layout);
  positions.app = { x: positions.app.x + 60, y: positions.app.y + 10 };
  const out = rerouteLayout(viz, layout, positions, SAMPLE_EDGES);
  for (const [id, p] of Object.entries(positions)) {
    near(out.nodes[id].x, p.x, 0.5);
    near(out.nodes[id].y, p.y, 0.5);
  }
  for (const e of SAMPLE_EDGES) assert.ok(out.routes[edgeKey(e.source, e.target)].tip, `${e.source}>${e.target} has no arrow tip`);
});

test("re-routed lines keep a place for their count", async () => {
  const viz = await loadViz();
  const layout = layoutView(viz, sampleView());
  const positions = positionsOf(layout);
  positions.app = { x: positions.app.x + 60, y: positions.app.y + 10 };
  for (const [key, route] of Object.entries(reroute(viz, layout, positions, SAMPLE_EDGES))) {
    assert.ok(route.label, `${key} lost its label position`);
    const [x, y] = route.label;
    const xs = route.points.map((p) => p[0]), ys = route.points.map((p) => p[1]);
    assert.ok(x > Math.min(...xs) - 20 && x < Math.max(...xs) + 20 && y > Math.min(...ys) - 20 && y < Math.max(...ys) + 20, `${key}: label far from its line`);
  }
});

test("no edges re-route to nothing", async () => {
  const viz = await loadViz();
  const layout = layoutView(viz, sampleView());
  assert.deepEqual(reroute(viz, layout, positionsOf(layout), []), {});
});

test("ids with quotes and backslashes survive the pinned DOT", async () => {
  const [a, b] = ['a"b', "c\\d"];
  const layout = { w: 200, h: 200, nodes: { [a]: { x: 50, y: 50, w: 60, h: 30 }, [b]: { x: 150, y: 150, w: 60, h: 30 } }, clusters: [], routes: {} };
  const routes = reroute(await loadViz(), layout, positionsOf(layout), [{ source: a, target: b }]);
  assert.ok(routes[edgeKey(a, b)]?.points.length);
});

test("a big view draws only the moved box's lines straight", async () => {
  const viz = counting(await loadViz());
  const nodes = Object.fromEntries(Array.from({ length: REROUTE_LIMIT + 1 }, (_, i) => [`n${i}`, { x: i * 100, y: (i % 3) * 80, w: 60, h: 30 }]));
  const layout = { w: 10200, h: 300, nodes, clusters: [], routes: {} };
  const edges = [edge("n0", "n1", 1), edge("n2", "n0", 1), edge("n3", "n4", 1)];
  const previous = Object.fromEntries(edges.map((e) => [edgeKey(e.source, e.target), { points: [[0, 0], [1, 1], [2, 2], [3, 3]], tip: [4, 4], label: null }]));
  const routes = routesAfterMove(viz, layout, positionsOf(layout), edges, previous, new Set(["n0"]));
  assert.equal(viz.routed, 0);
  assert.equal(routes["n3>n4"], previous["n3>n4"]);
  assert.notEqual(routes["n0>n1"], previous["n0>n1"]);
  assert.notEqual(routes["n2>n0"], previous["n2>n0"]);
  assert.deepEqual(routes["n0>n1"].points[0], routes["n0>n1"].points[1]);
});

test("straight routes start and end on the borders", () => {
  const r = straightRoute({ x: 0, y: 0 }, { w: 40, h: 20 }, { x: 100, y: 0 }, { w: 40, h: 20 });
  assert.deepEqual(r.points[0], [21, 0]);
  assert.deepEqual(r.tip, [79, 0]);
  assert.equal(r.points.length, 4);
  assert.deepEqual(r.label, [50, -9]);
});

test("a cluster frame follows its members", async () => {
  const layout = layoutView(await loadViz(), sampleView());
  const positions = positionsOf(layout);
  positions["core.api"] = { x: positions["core.api"].x + 100, y: positions["core.api"].y };
  const [before] = layout.clusters;
  const [after] = clusterFrames(layout, positions);
  near(after.x, before.x);
  near(after.w, before.w + 100);
});

test("the drawing's box is Graphviz's own and 4 pt around it", async () => {
  const layout = layoutView(await loadViz(), sampleView());
  const box = extent(layout, {}, layout.routes, layout.clusters);
  near(box.x, -4);
  near(box.y, -4);
  near(box.w, layout.w + 8);
  near(box.h, layout.h + 8);
});

test("the drawing's box grows for a box dragged past the edge", async () => {
  const layout = layoutView(await loadViz(), sampleView());
  const positions = positionsOf(layout);
  positions.app = { x: -50, y: positions.app.y };
  const box = extent(layout, positions, layout.routes, clusterFrames(layout, positions));
  near(box.x, -50 - layout.nodes.app.w / 2 - 4);
  near(box.x + box.w, layout.w + 4);
});

test("the drawing's box grows for a line that runs outside it, with its tip and count", () => {
  const layout = { w: 100, h: 50, nodes: { a: { x: 50, y: 25, w: 20, h: 10 } }, clusters: [], routes: {} };
  const route = { points: [[10, 10], [-30, 10], [10, 70], [10, 20]], tip: [140, 20], label: [20, -15] };
  assert.deepEqual(extent(layout, {}, { "a>b": route }, []), { x: -34, y: -19, w: 178, h: 93 });
});

// ---------- placing the boxes, then routing every line ----------

// What to_layout_dot writes for module boxes with no marks: rows and main lines.
function layoutDot(nodes, edges) {
  const rows = Map.groupBy(nodes, (n) => n.layer);
  return ['digraph "t" {', "  rankdir=TB; newrank=true; splines=true; nodesep=0.5; ranksep=0.5;",
    '  node [shape=box style="rounded,filled" fontname="Helvetica"];',
    ...[...rows.keys()].sort((a, b) => a - b).map((layer) => `  { rank=same; ${rows.get(layer).map((n) => `"${n.id}"`).join(" ")} }`),
    ...nodes.map((n) => `  "${n.id}" [label="${n.name}" penwidth=2];`),
    ...edges.filter((e) => e.main).map((e) => `  "${e.source}" -> "${e.target}";`), "}", ""].join("\n");
}

const viewOf = (nodes, edges) => ({ root: "t", nodes, edges, dot: layoutDot(nodes, edges) });
const module = (id, layer) => node(id, { kind: "module", layer });

// Four boxes and five lines: `a -> d` is implied, and `b` and `c` import each other.
const IMPLIED = edge("a", "d", 1, { main: false });
const fourBoxes = () => viewOf(
  [module("a", 0), module("b", 1), module("c", 2), module("d", 2)],
  [edge("a", "b", 1), IMPLIED, edge("b", "c", 1, { in_cycle: true }), edge("b", "d", 1), edge("c", "b", 1, { in_cycle: true, main: false, against: true })],
);

const parsed = (viz, view) => parseLayout(viz.renderJSON(view.dot)).routes;
const isStraight = ({ points: [a, b, c, d, ...more] }) => !more.length && distance(a, b) === 0 && distance(c, d) === 0;

// Halfway between a line's start and its tip, for lines that do not bend.
const middle = ({ points: [start], tip }) => [(start[0] + tip[0]) / 2, (start[1] + tip[1]) / 2];
// How far the middle of a line is from another line that does not bend.
function apart(route, { points: [[x, y]], tip }) {
  const [mx, my] = middle(route);
  return Math.abs((tip[0] - x) * (my - y) - (tip[1] - y) * (mx - x)) / distance([x, y], tip);
}

test("every line of the view is routed, also one the layout leaves out", async () => {
  const view = fourBoxes();
  const { routes } = layoutView(await loadViz(), view);
  assert.deepEqual(Object.keys(routes).sort(), ["a>b", "a>d", "b>c", "b>d", "c>b"]);
  for (const [key, r] of Object.entries(routes)) assert.ok(r.points.length >= 4 && r.tip && r.label, `${key} is not whole`);
});

test("a line that is added to the view moves no box", async () => {
  const viz = await loadViz();
  const view = fourBoxes();
  const { routes: some, ...without } = layoutView(viz, { ...view, edges: view.edges.filter((e) => e !== IMPLIED) });
  const { routes: all, ...placed } = layoutView(viz, view);
  assert.deepEqual(placed, without);
  assert.equal(Object.keys(all).length, Object.keys(some).length + 1);
});

test("two boxes that import each other get two lines, 10 pt apart", async () => {
  const { routes } = layoutView(await loadViz(), fourBoxes());
  near(apart(routes["b>c"], routes["c>b"]), 10, 0.5);
  for (const [one, other] of [["b>c", "c>b"], ["c>b", "b>c"]]) {
    const count = routes[one].label;
    assert.ok(distance(count, middle(routes[one])) < distance(count, middle(routes[other])), `${one}'s count is nearer the other line`);
  }
});

test("a pair stays side by side when one of its boxes is dropped elsewhere", async (t) => {
  const viz = await loadViz();
  const view = fourBoxes();
  const layout = layoutView(viz, view);
  const positions = { c: { x: layout.nodes.c.x - 60, y: layout.nodes.c.y + 30 } };
  t.mock.method(console, "warn", () => {});
  for (const graphviz of [viz, failing(viz)]) {
    const routes = routesAfterMove(graphviz, layout, positions, view.edges, layout.routes, new Set(["c"]));
    near(apart(routes["b>c"], routes["c>b"]), 10, 0.5);
  }
});

test("rows follow the layers", async () => {
  const view = fourBoxes();
  const { nodes } = layoutView(await loadViz(), view);
  for (const a of view.nodes) {
    for (const b of view.nodes) if (a.layer < b.layer) assert.ok(nodes[a.id].y < nodes[b.id].y, `${a.id} is not above ${b.id}`);
  }
  near(nodes.c.y, nodes.d.y);
});

test("published components share their package's row", async () => {
  const { nodes } = layoutView(await loadViz(), sampleView());
  near(nodes["core.api"].y, nodes.core.y, 1);
  assert.ok(nodes.app.y < nodes.core.y);
});

test("past 100 boxes main lines keep their first route and the rest are straight", async () => {
  const many = Array.from({ length: REROUTE_LIMIT + 1 }, (_, i) => module(`n${i}`, Math.floor(i / 10)));
  const main = [edge("n0", "n10", 1), edge("n10", "n20", 1), edge("n3", "n14", 1)];
  const view = viewOf(many, [...main, edge("n0", "n20", 1, { main: false }), edge("n14", "n3", 1, { main: false, against: true })]);
  const viz = counting(await loadViz());
  const { routes } = layoutView(viz, view);
  assert.equal(viz.routed, 0);
  const first = parsed(viz, view);
  assert.deepEqual(routes["n0>n10"], first["n0>n10"]);
  assert.deepEqual(routes["n10>n20"], first["n10>n20"]);
  assert.ok(isStraight(routes["n0>n20"]) && isStraight(routes["n14>n3"]));
  near(apart(routes["n3>n14"], first["n3>n14"]), 5);  // a pair, so it steps aside
});

test("a routing that fails still draws every line", async (t) => {
  const warn = t.mock.method(console, "warn", () => {});
  const viz = await loadViz();
  const view = fourBoxes();
  const { nodes, routes } = layoutView(failing(viz), view);
  assert.equal(Object.keys(nodes).length, 4);
  assert.equal(Object.keys(routes).length, 5);
  assert.deepEqual(routes["a>b"], parsed(viz, view)["a>b"]);
  assert.ok(isStraight(routes["a>d"]) && isStraight(routes["c>b"]));
  for (const r of Object.values(routes)) assert.ok(r.tip && r.label);
  assert.equal(warn.mock.callCount(), 1);
});

test("a routing that fails after a drop draws the moved box's lines straight", async (t) => {
  const warn = t.mock.method(console, "warn", () => {});
  const viz = await loadViz();
  const view = fourBoxes();
  const layout = layoutView(viz, view);
  const broken = vizRouting(viz, () => { throw new Error("out of memory"); });
  const routes = routesAfterMove(broken, layout, { d: { x: 300, y: 200 } }, view.edges, layout.routes, new Set(["d"]));
  assert.equal(routes["a>b"], layout.routes["a>b"]);
  assert.ok(isStraight(routes["a>d"]) && isStraight(routes["b>d"]));
  assert.equal(warn.mock.callCount(), 1);
});

test("a view without lines is not routed", async () => {
  const viz = counting(await loadViz());
  const layout = layoutView(viz, viewOf([module("a", 0), module("b", 0)], []));
  assert.equal(viz.routed, 0);
  assert.deepEqual(layout.routes, {});
  assert.deepEqual(Object.keys(layout.nodes).sort(), ["a", "b"]);
});

test("a line whose box is not in the layout is left out", async () => {
  const view = fourBoxes();
  const { nodes, routes } = layoutView(await loadViz(), { ...view, edges: [...view.edges, edge("a", "gone", 1, { main: false })] });
  assert.equal(Object.keys(routes).length, 5);
  assert.ok(!("gone" in nodes));
});

// ---------- a pair's ends stay on their boxes ----------

const boxed = (boxes) => ({ w: 600, h: 400, clusters: [], routes: {}, nodes: boxes });
const box = (x, y, w = 54, h = 36) => ({ x, y, w, h });
// How far a point is outside a box; negative inside it.
const outside = (b, [x, y]) => Math.max(Math.abs(x - b.x) - b.w / 2, Math.abs(y - b.y) - b.h / 2);
const PAIR = [edge("a", "b", 1), edge("b", "a", 1)];

test("a slanted pair starts and ends where each line alone would, at its boxes", async (t) => {
  t.mock.method(console, "warn", () => {});
  const viz = await loadViz();
  const keys = new Set(["a>b", "b>a"]);
  for (const [sideways, down] of [[120, 72], [-120, 72], [40, 72], [200, 90], [150, 10]]) {
    const layout = boxed({ a: box(250, 100), b: box(250 + sideways, 100 + down) });
    const ways = {
      routed: (edges) => reroute(viz, layout, {}, edges),
      straight: (edges) => routesAfterMove(failing(viz), layout, {}, edges, {}, new Set()),
      preview: (edges) => Object.fromEntries(edges.map((e) => [edgeKey(e.source, e.target), straightLine(layout, {}, edges.length > 1 ? keys : new Set(), e)])),
    };
    for (const [way, route] of Object.entries(ways)) {
      const pair = route(PAIR);
      for (const e of PAIR) {
        const key = edgeKey(e.source, e.target), where = `${way} ${key}, ${sideways} across`;
        const alone = route([e])[key], line = pair[key], [from, to] = [layout.nodes[e.source], layout.nodes[e.target]];
        near(outside(to, line.tip), outside(to, alone.tip), 0.01);
        near(outside(from, line.points[0]), outside(from, alone.points[0]), 0.01);
        near(distance(line.tip, line.points.at(-1)), distance(alone.tip, alone.points.at(-1)), 0.01);
        near(apart(line, pair[edgeKey(e.target, e.source)]), 10, 0.5);
        if (way !== "routed") assert.ok(isStraight(line), `${where} is bent`);
      }
    }
  }
});

test("a line of a pair that would miss its box ends at the box's nearest corner", () => {
  const [a, b] = [box(60, 20, 40, 20), box(100, 200, 40, 20)];
  // Down the right side of `b`: 5 pt to its left, at x 123, it would pass the box by.
  const route = { points: [[60, 31], [60, 60], [100, 60], [110, 90], [118, 110], [118, 150], [118, 179]], tip: [118, 189], label: [110, 80] };
  const line = besideItsReverse(new Set(["a>b", "b>a"]), PAIR[0], route, a, b);
  near(line.tip[0], 121);
  near(line.tip[1], 189);
  near(distance(line.tip, line.points.at(-1)), 10);
  near(distance(line.points[3], route.points[3]), 5, 0.01);  // only its end gives way
});

// ---------- counts keep off the boxes ----------

// A count's own size: 10 pt type, about 6 pt a digit, centred on its place.
const touches = ([x, y], count, b) => Math.abs(x - b.x) < b.w / 2 + 3 * String(count).length && Math.abs(y - b.y) < b.h / 2 + 5;
const free = (label, count, layout, positions = {}) =>
  !Object.entries(layout.nodes).some(([id, n]) => touches(label, count, { ...n, ...positions[id] }));
const DOWN = edge("a", "b", 1);
const downTo = (more) => boxed({ a: box(100, 20), b: box(100, 200), ...more });

test("a count goes to the other side of its line when a box is in its place", async (t) => {
  t.mock.method(console, "warn", () => {});
  const viz = await loadViz();
  // 6 pt to the right of the line, where its count goes, and level with it.
  const layout = downTo({ c: box(133, 110) });
  for (const graphviz of [viz, failing(viz)]) {
    const alone = routesAfterMove(graphviz, downTo({}), {}, [DOWN], {}, new Set())["a>b"];
    near(alone.label[0], 109, 0.5);
    const route = routesAfterMove(graphviz, layout, {}, [DOWN], {}, new Set())["a>b"];
    near(route.label[0], 91, 0.5);
    near(route.label[1], alone.label[1], 0.5);
    assert.deepEqual([route.points, route.tip], [alone.points, alone.tip]);
  }
});

test("a count moves along its line when both sides are taken, and stays when the whole line is", () => {
  const straight = straightRoute(box(100, 20), box(100, 20), box(100, 200), box(100, 200));
  const beside = (h) => [box(133, 110, 54, h), box(67, 110, 54, h)];
  const moved = clearOfBoxes(straight, 1, beside(36)).label;
  assert.ok(beside(36).every((b) => !touches(moved, 1, b)));
  near(Math.abs(moved[0] - 100), 9, 0.01);
  assert.ok(Math.abs(moved[1] - 110) < 40, `${moved[1]} is far from the middle`);
  assert.deepEqual(clearOfBoxes(straight, 1, beside(300)).label, straight.label);
});

test("a count is as wide as its digits", () => {
  const straight = straightRoute(box(100, 20), box(100, 20), box(100, 200), box(100, 200));
  const near2 = [box(141, 110)];  // from x 114 on, 5 pt from the middle of the count
  assert.deepEqual(clearOfBoxes(straight, 7, near2).label, straight.label);
  near(clearOfBoxes(straight, 1234, near2).label[0], 91, 0.01);
});

test("the counts of a pair keep off the boxes too", async (t) => {
  t.mock.method(console, "warn", () => {});
  const viz = await loadViz();
  const layout = downTo({ c: box(138, 110), d: box(62, 110) });
  for (const graphviz of [viz, failing(viz)]) {
    const routes = routesAfterMove(graphviz, layout, {}, PAIR, {}, new Set());
    for (const r of Object.values(routes)) assert.ok(free(r.label, 1, layout), `a count sits on a box at ${r.label}`);
  }
});

test("a box dropped on a count sends it away, and taken off it brings it back", async (t) => {
  t.mock.method(console, "warn", () => {});
  const viz = await loadViz();
  const layout = downTo({ c: box(300, 110) });
  for (const graphviz of [viz, failing(viz)]) {
    const first = routesAfterMove(graphviz, layout, {}, [DOWN], {}, new Set());
    const onIt = { c: { x: 133, y: 110 } };
    const dropped = routesAfterMove(graphviz, layout, onIt, [DOWN], first, new Set(["c"]));
    assert.ok(!free(first["a>b"].label, 1, layout, onIt) && free(dropped["a>b"].label, 1, layout, onIt));
    const back = routesAfterMove(graphviz, layout, { c: { x: 300, y: 110 } }, [DOWN], dropped, new Set(["c"]));
    assert.deepEqual(back["a>b"].label, first["a>b"].label);
  }
});

test("no count of an opened view sits on a box", async () => {
  // `a -> d` passes b and c closely, with its count between them and beside them.
  const nodes = [module("a", 0), module("b", 1), module("c", 2), module("d", 3), module("e", 1), module("f", 2)];
  const edges = [edge("a", "b", 12), edge("b", "c", 1), edge("c", "d", 3), edge("a", "d", 140, { main: false }), edge("a", "e", 1),
    edge("e", "f", 1), edge("f", "d", 1), edge("b", "d", 25, { main: false }), edge("e", "c", 1), edge("b", "f", 7), edge("e", "d", 9, { main: false })];
  const layout = layoutView(await loadViz(), viewOf(nodes, edges));
  for (const e of edges) assert.ok(free(layout.routes[edgeKey(e.source, e.target)].label, e.count, layout), `the count of ${e.source} -> ${e.target} sits on a box`);
});

// ---------- counts keep off each other ----------

// Two counts touch when the room their digits take meets.
const meet = (one, m, other, n) =>
  Math.abs(one[0] - other[0]) < 3 * (String(m).length + String(n).length) && Math.abs(one[1] - other[1]) < 10;
// `a -> b` goes straight down and `c -> d` crosses it halfway, so both counts want the
// same place.
const CROSSED = boxed({ a: box(100, 20), b: box(100, 200), c: box(24, 20), d: box(184, 200) });
const crossing = (one = {}, other = {}) => [edge("a", "b", 1, one), edge("c", "d", 1, other)];
const labelsOf = (graphviz, layout, edges, positions = {}, previous = {}, moved = new Set()) =>
  Object.fromEntries(Object.entries(routesAfterMove(graphviz, layout, positions, edges, previous, moved)).map(([key, r]) => [key, r.label]));

test("a count keeps off the count placed before it, which stays where it is", async (t) => {
  t.mock.method(console, "warn", () => {});
  const viz = await loadViz();
  for (const graphviz of [viz, failing(viz)]) {
    const [down, across] = crossing();
    const alone = { ...labelsOf(graphviz, CROSSED, [down]), ...labelsOf(graphviz, CROSSED, [across]) };
    assert.ok(meet(alone["a>b"], 1, alone["c>d"], 1));
    const both = labelsOf(graphviz, CROSSED, [down, across]);
    assert.deepEqual(both["a>b"], alone["a>b"]);
    assert.ok(!meet(both["a>b"], 1, both["c>d"], 1), `the counts touch at ${both["a>b"]} and ${both["c>d"]}`);
    assert.ok(free(both["c>d"], 1, CROSSED));
  }
});

test("the digits of both counts say whether they touch", async (t) => {
  t.mock.method(console, "warn", () => {});
  // Two lines straight down, 20 pt apart, and so are their counts.
  const layout = boxed({ a: box(100, 20, 10), b: box(100, 200, 10), c: box(120, 20, 10), d: box(120, 200, 10) });
  const second = (m, n) => labelsOf(failing(null), layout, [edge("a", "b", m), edge("c", "d", n)])["c>d"];
  for (const [m, n] of [[1, 1], [1234, 1], [1, 1234], [123, 123]]) assert.deepEqual(second(m, n), [129, 110]);
  for (const [m, n] of [[1234, 123], [123, 1234]]) {
    assert.notDeepEqual(second(m, n), [129, 110]);
    assert.ok(!meet([109, 110], m, second(m, n), n), `${m} and ${n} touch`);
  }
});

test("a line that can be hidden gives way to one that is always drawn, then the view's order decides", async (t) => {
  t.mock.method(console, "warn", () => {});
  const implied = { main: false };
  const first = (one, other) => {
    const both = labelsOf(failing(null), CROSSED, crossing(one, other));
    assert.ok(!meet(both["a>b"], 1, both["c>d"], 1));
    const alone = labelsOf(failing(null), CROSSED, crossing(one, other).slice(0, 1));
    return distance(both["a>b"], alone["a>b"]) === 0 ? "a>b" : "c>d";
  };
  for (const drawn of [{}, { main: false, against: true }, { main: false, violation: true }, { main: false, planned: true }]) {
    assert.equal(first(implied, drawn), "c>d", JSON.stringify(drawn));
    assert.equal(first(drawn, implied), "a>b", JSON.stringify(drawn));
    assert.equal(first(drawn, {}), "a>b", JSON.stringify(drawn));
  }
  assert.equal(first(implied, implied), "a>b");
});

test("a count rather touches another count than a box, and stays when nothing is free", () => {
  const straight = straightRoute(box(100, 20), box(100, 20), box(100, 200), box(100, 200));
  const everywhere = [{ x: 100, y: 110, w: 60, h: 300 }];  // as if counts took the whole line
  assert.deepEqual(clearOfBoxes(straight, 1, [], everywhere).label, straight.label);
  near(clearOfBoxes(straight, 1, [box(133, 110)], everywhere).label[0], 91, 0.01);
  assert.deepEqual(clearOfBoxes(straight, 1, everywhere, everywhere).label, straight.label);
});

test("a count goes back when the count in its way is gone", async (t) => {
  t.mock.method(console, "warn", () => {});
  const viz = await loadViz();
  for (const graphviz of [viz, failing(viz)]) {
    const alone = labelsOf(graphviz, CROSSED, crossing().slice(1));
    const opened = routesAfterMove(graphviz, CROSSED, {}, crossing(), {}, new Set());
    assert.notDeepEqual(opened["c>d"].label, alone["c>d"]);
    const aside = { b: { x: 400, y: 200 } };
    assert.deepEqual(labelsOf(graphviz, CROSSED, crossing(), aside, opened, new Set(["b"]))["c>d"], alone["c>d"]);
  }
});

test("a pair's counts and a line across it keep off each other", async (t) => {
  t.mock.method(console, "warn", () => {});
  const viz = await loadViz();
  const edges = [...crossing(), edge("b", "a", 1, { main: false, against: true })];
  for (const graphviz of [viz, failing(viz)]) {
    const labels = Object.values(labelsOf(graphviz, CROSSED, edges));
    labels.forEach((one, i) => labels.slice(i + 1).forEach((other) => assert.ok(!meet(one, 1, other, 1), `${one} and ${other} touch`)));
  }
});

test("no two counts of an opened view touch", async () => {
  // The demo's `shop.orders`: `checkout -> order` and `place_order -> gateway` cross.
  const nodes = [module("place_order", 0), module("checkout", 1), module("store", 1), module("catalog", 2), module("gateway", 2), module("order", 2)];
  const edges = [edge("checkout", "catalog", 1), edge("checkout", "gateway", 1), edge("checkout", "order", 1), edge("place_order", "checkout", 4),
    edge("place_order", "gateway", 1, { main: false }), edge("place_order", "order", 1, { main: false }), edge("place_order", "store", 1), edge("store", "order", 1)];
  const { routes } = layoutView(await loadViz(), viewOf(nodes, edges));
  const counts = edges.map((e) => [edgeKey(e.source, e.target), routes[edgeKey(e.source, e.target)].label, e.count]);
  counts.forEach(([key, at, n], i) => counts.slice(i + 1).forEach(([other, there, m]) => assert.ok(!meet(at, n, there, m), `the counts of ${key} and ${other} touch`)));
});

test("a view with no boxes is as big as Graphviz says, and 4 pt around it", () => {
  assert.deepEqual(extent({ nodes: {}, w: 8, h: 9 }, {}, {}, []), { x: -4, y: -4, w: 16, h: 17 });
});
