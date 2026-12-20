// The side panel's wording for the extraction warnings, read from what it writes into a
// page that is only as real as the panel needs.
import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { openSource, openWarnings } from "../../src/archview/ui/panel.js";
import { state } from "../../src/archview/ui/state.js";

const unread = { kind: "unreadable_file", module: "shop.old", file: "shop/old.py", line: 1, text: "print 1", target: "not <valid> Python 3" };
const dynamic = { kind: "dynamic_import", module: "shop.old", file: "shop/old.py", line: 2, text: "import_module(x)", target: null };
const unresolved = { kind: "unresolved_import", module: "shop.old", file: "shop/old.py", line: 3, text: "import './x'", target: "./x" };

let page;

beforeEach(() => {
  page = {};
  const element = () => ({ classList: { add() {}, remove() {} }, querySelectorAll: () => [] });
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
