import assert from "node:assert/strict";
import { test } from "node:test";

import {
  clusterFrames, edgeKey, extent, layoutView, parseLayout, REROUTE_LIMIT, reroute, rerouteLayout, routesAfterMove, straightRoute,
} from "../../src/archview/ui/layout.js";
import { edge, loadViz, node, sampleView } from "./support.mjs";

const near = (a, b, tol = 0.1) => assert.ok(Math.abs(a - b) <= tol, `${a} is not within ${tol} of ${b}`);
const distance = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1]);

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

const SAMPLE_EDGES = [{ source: "app", target: "core.api" }, { source: "app", target: "core" }];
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

test("a big view draws only the moved box's lines straight", () => {
  const nodes = Object.fromEntries(Array.from({ length: REROUTE_LIMIT + 1 }, (_, i) => [`n${i}`, { x: i * 100, y: (i % 3) * 80, w: 60, h: 30 }]));
  const layout = { w: 10200, h: 300, nodes, clusters: [], routes: {} };
  const edges = [{ source: "n0", target: "n1" }, { source: "n2", target: "n0" }, { source: "n3", target: "n4" }];
  const previous = Object.fromEntries(edges.map((e) => [edgeKey(e.source, e.target), { points: [[0, 0], [1, 1], [2, 2], [3, 3]], tip: [4, 4], label: null }]));
  const routes = routesAfterMove(null, layout, positionsOf(layout), edges, previous, new Set(["n0"]));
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

// The real Graphviz, except that `route` answers when the lines are routed.
const vizRouting = (viz, route) => ({
  renderJSON: (dot) => viz.renderJSON(dot),
  render: (dot, options) => (options.engine === "neato" ? route(dot, options) : viz.render(dot, options)),
});
const failing = (viz) => vizRouting(viz, () => ({ status: "failure", errors: [] }));
const parsed = (viz, view) => parseLayout(viz.renderJSON(view.dot)).routes;
const isStraight = ({ points: [a, b, c, d, ...more] }) => !more.length && distance(a, b) === 0 && distance(c, d) === 0;

// Halfway between a line's start and its tip, for lines that do not bend.
const middle = ({ points: [start], tip }) => [(start[0] + tip[0]) / 2, (start[1] + tip[1]) / 2];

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
  near(distance(middle(routes["b>c"]), middle(routes["c>b"])), 10, 0.5);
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
    near(distance(middle(routes["b>c"]), middle(routes["c>b"])), 10, 0.5);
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
  const viz = await loadViz();
  const { routes } = layoutView(vizRouting(viz, () => assert.fail("a view this big is not routed again")), view);
  const first = parsed(viz, view);
  assert.deepEqual(routes["n0>n10"], first["n0>n10"]);
  assert.deepEqual(routes["n10>n20"], first["n10>n20"]);
  assert.ok(isStraight(routes["n0>n20"]) && isStraight(routes["n14>n3"]));
  near(distance(middle(routes["n3>n14"]), middle(first["n3>n14"])), 5);  // a pair, so it steps aside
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
  const viz = vizRouting(await loadViz(), () => assert.fail("there is no line to route"));
  const layout = layoutView(viz, viewOf([module("a", 0), module("b", 0)], []));
  assert.deepEqual(layout.routes, {});
  assert.deepEqual(Object.keys(layout.nodes).sort(), ["a", "b"]);
});

test("a line whose box is not in the layout is left out", async () => {
  const view = fourBoxes();
  const { nodes, routes } = layoutView(await loadViz(), { ...view, edges: [...view.edges, edge("a", "gone", 1, { main: false })] });
  assert.equal(Object.keys(routes).length, 5);
  assert.ok(!("gone" in nodes));
});
