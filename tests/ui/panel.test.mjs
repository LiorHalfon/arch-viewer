// The side panel's wording for the extraction warnings, read from what it writes into a
// page that is only as real as the panel needs.
import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { edgeKey } from "../../src/archview/ui/layout.js";
import { closePanel, openEdge, openSource, openWarnings } from "../../src/archview/ui/panel.js";
import { openNode } from "../../src/archview/ui/report.js";
import { state } from "../../src/archview/ui/state.js";
import { edge as line, node } from "./support.mjs";

const unread = { kind: "unreadable_file", module: "shop.old", file: "shop/old.py", line: 1, text: "print 1", target: "not <valid> Python 3" };
const dynamic = { kind: "dynamic_import", module: "shop.old", file: "shop/old.py", line: 2, text: "import_module(x)", target: null };
const unresolved = { kind: "unresolved_import", module: "shop.old", file: "shop/old.py", line: 3, text: "import './x'", target: "./x" };

let page;

beforeEach(() => {
  page = {};
  const element = () => ({ classList: { add() {}, remove() {} }, querySelector: () => null, querySelectorAll: () => [] });
  globalThis.document = { getElementById: (id) => (page[id] ??= element()), querySelectorAll: () => [] };
  globalThis.window = {};
  globalThis.CSS = { escape: String };
  state.project = { project: "shop", separator: ".", language: "python", warnings: [unread, dynamic, unresolved] };
});

const found = (pattern) => [...page["panel-body"].innerHTML.matchAll(pattern)].map((m) => m[1]);

test("the warnings list says why a file could not be read, and what that costs", () => {
  openWarnings();

  assert.deepEqual(found(/class="target">(.*?)<\/div>/g), [
    "not &lt;valid&gt; Python 3; its imports are missing",
    "target not a literal",
    "could not resolve ./x",
  ]);
});

test("the mark beside a source line says what is wrong with it", async () => {
  const source = { file: "shop/old.py", text: "print 1\nimport_module(x)\nimport './x'\n", abstract: false, imports: [], warnings: [unread, dynamic, unresolved] };
  globalThis.fetch = async () => Response.json(source);

  await openSource("shop.old");

  assert.deepEqual(found(/title="(.*?)">\d+⚠/g), [
    "unreadable file: not &lt;valid&gt; Python 3",
    "dynamic import: not followed",
    "unresolved import: not resolved",
  ]);
});

test("a line's badge says when it goes up, and another line in a tangle keeps the short word", async () => {
  const { openEdge } = await import("../../src/archview/ui/panel.js");
  const edge = { source: "shop.a", target: "shop.b", count: 1, imports: [], in_cycle: true, against: false };
  globalThis.document.querySelectorAll = () => [];
  globalThis.document.querySelector = () => null;
  openEdge(edge);
  assert.match(page["panel-title"].innerHTML, /<span class="badge">cycle<\/span>/);
  openEdge({ ...edge, against: true });
  assert.match(page["panel-title"].innerHTML, /<span class="badge">in a cycle, against the flow<\/span>/);
});

// The diagram as the marks on it: select() finds the box or line a selector names, and
// `.selected` finds what is marked now.
function marksOnTheDiagram() {
  const marked = new Set();
  const found = (selector) => ({ classList: { add: () => marked.add(selector), remove: () => marked.delete(selector) } });
  globalThis.document.querySelectorAll = (selector) => (selector === "#graph .selected" ? [...marked].map(found) : [found(selector)]);
  return marked;
}
const A_TO_B = '#graph g.edge[data-source="shop.a"][data-target="shop.b"]';

test("the panel of a line, a box or a file leaves its mark on the diagram, and only that one", async () => {
  const marked = marksOnTheDiagram();
  globalThis.fetch = async () => Response.json({ file: "shop/b.py", text: "", abstract: false, imports: [], warnings: [] });
  state.view = { nodes: [node("shop.a")], edges: [line("shop.a", "shop.b", 1)], project: "shop", separator: "." };

  openEdge(state.view.edges[0]);
  assert.deepEqual([...marked], [A_TO_B]);
  assert.equal(state.openLine, edgeKey("shop.a", "shop.b"));

  openNode(state.view.nodes[0]);
  assert.deepEqual([...marked], ['#graph g.node[data-id="shop.a"]']);
  assert.equal(state.openLine, null);

  openEdge(state.view.edges[0]);
  await openSource("shop.b");
  assert.deepEqual([...marked], ['#graph g.node[data-id="shop.b"]']);
  assert.equal(state.openLine, null);
});

test("another panel, or none, leaves no line open and nothing marked", () => {
  const marked = marksOnTheDiagram();
  for (const next of [openWarnings, closePanel]) {
    openEdge(line("shop.a", "shop.b", 1));
    assert.ok(marked.has(A_TO_B) && state.openLine);
    next();
    assert.deepEqual([[...marked], state.openLine], [[], null], next.name);
  }
});
