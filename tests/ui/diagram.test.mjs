// The open line and the pinned focus through the page's own draw(), on a view that
// Graphviz laid out and a page that is only as real as drawing needs.
import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { clearFocus, hiddenLines, layOut, pin, redraw } from "../../src/archview/ui/diagram.js";
import { edgeKey } from "../../src/archview/ui/layout.js";
import { closePanel, openEdge } from "../../src/archview/ui/panel.js";
import { state } from "../../src/archview/ui/state.js";
import { bindMenus } from "../../src/archview/ui/toolbar.js";
import { edge, loadViz, node } from "./support.mjs";

// a → b → c → d, and the two lines that chain already makes; the rest bring it past 30.
const [AC, BD] = [edgeKey("a", "c"), edgeKey("b", "d")];
const chain = [["a", "b"], ["b", "c"], ["c", "d"]];
const others = Array.from({ length: 28 }, (_, i) => ["a", `x${i}`]);
const main = [...chain, ...others];
const view = {
  root: "t", project: "t", separator: ".", cycles: [],
  nodes: [...new Set(main.flat())].map((id) => node(id, { kind: "module" })),
  edges: [...main.map(([s, t]) => edge(s, t, 1)), edge("a", "c", 1, { main: false }), edge("b", "d", 1, { main: false })],
  dot: `digraph { node [shape=box]; ${main.map(([s, t]) => `${s} -> ${t};`).join(" ")} }`,
};

const viz = await loadViz();  // before there is a page: the build looks for its own script tag in one
let page, exports;

const element = () => ({
  style: { setProperty() {} }, classList: { add() {}, remove() {}, toggle() {}, contains: () => false }, setAttribute() {}, addEventListener() {},
  clientWidth: 800, clientHeight: 600, scrollLeft: 0, scrollTop: 0, innerHTML: "",
  querySelector: (selector) => (selector === "svg" ? element() : null), querySelectorAll: () => [],
});
// The classes of a line in the drawing.
const classesOf = (source, target) => page.graph.innerHTML.match(new RegExp(`<g class="([^"]*)" data-source="${source}" data-target="${target}"`))[1];
const open = (source, target) => openEdge(view.edges.find((e) => e.source === source && e.target === target));

beforeEach(() => {
  page = {};
  exports = [{ dataset: { export: "svg" } }];
  globalThis.document = {
    getElementById: (id) => (page[id] ??= element()), querySelectorAll: (selector) => (selector === "[data-export]" ? exports : []),
    createElement: () => ({ click() {}, remove() {} }), body: { append() {} },
  };
  globalThis.CSS = { escape: String };
  Object.assign(state, { viz, project: { repo: "t", project: "t", separator: ".", warnings: [] }, view, root: "t", openLine: null, sticky: null, zoom: 1 });
  state.options.everyLine = false;
  layOut(view);
  redraw();
});

test("a quiet line whose panel is open is marked each time the map is drawn, until the panel closes", () => {
  assert.equal(classesOf("a", "c"), "edge quiet");
  open("a", "c");
  redraw();
  assert.equal(classesOf("a", "c"), "edge quiet selected");
  assert.equal(classesOf("b", "d"), "edge quiet");
  closePanel();
  redraw();
  assert.equal(classesOf("a", "c"), "edge quiet");
});

test("the lines hidden now are the quiet ones outside a pinned focus and without an open panel", () => {
  assert.deepEqual([...hiddenLines()], [AC, BD]);
  pin(new Set(["a", "b", "c"]), "the first three");
  assert.deepEqual([...hiddenLines()], [BD]);
  open("b", "d");
  assert.deepEqual([...hiddenLines()], []);
  clearFocus();
  assert.deepEqual([...hiddenLines()], [AC]);
  closePanel();
  assert.deepEqual([...hiddenLines()], [AC, BD]);
});

test("an exported picture leaves out the lines hidden now, and no other", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });  // the download lets its file go after a second
  let file;
  t.mock.method(URL, "createObjectURL", (blob) => { file = blob; return "blob:test"; });
  bindMenus({ onFilter() {} });
  pin(new Set(["a", "b", "c"]), "the first three");
  await exports[0].onclick();
  const svg = await file.text();
  assert.ok(svg.includes('data-source="a" data-target="c"') && !svg.includes('data-source="b" data-target="d"'));
  assert.ok(svg.includes("1 of 33 dependencies not drawn"));
});
