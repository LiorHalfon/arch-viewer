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

const textless = { file: "src/a b/x.py", text: null, abstract: false, imports: [], warnings: [] };
const RAW = "https://raw.example/o/r/abc/";

test("a file's text comes from its address when the saved answer has none", async () => {
  state.snapshot = { raw: RAW, answers: { "source?module=shop.x": textless } };
  const asked = [];
  globalThis.fetch = async (url) => { asked.push(url); return new Response("import os\n"); };

  await openSource("shop.x");

  assert.deepEqual(asked, ["https://raw.example/o/r/abc/src/a%20b/x.py"]);
  assert.match(page["panel-body"].innerHTML, /import os/);
  state.snapshot = null;
});

test("a file GitHub no longer has says so", async () => {
  state.snapshot = { raw: RAW, answers: { "source?module=shop.x": textless } };
  globalThis.fetch = async () => new Response("", { status: 404 });

  await openSource("shop.x");

  assert.match(page["panel-title"].innerHTML, /src\/a b\/x\.py/);
  assert.match(page["panel-body"].innerHTML, /GitHub no longer has this file at this commit\./);
  state.snapshot = null;
});

test("a request that fails says so the same way", async () => {
  state.snapshot = { raw: RAW, answers: { "source?module=shop.x": textless } };
  globalThis.fetch = async () => { throw new TypeError("offline"); };

  await openSource("shop.x");

  assert.match(page["panel-body"].innerHTML, /GitHub no longer has this file/);
  state.snapshot = null;
});

test("a late file does not replace what the visitor opened meanwhile", async () => {
  state.snapshot = { raw: RAW, answers: { "source?module=shop.x": textless } };
  let release;
  globalThis.fetch = () => new Promise((resolve) => { release = () => resolve(new Response("late text")); });

  const loading = openSource("shop.x");
  await new Promise((resolve) => setImmediate(resolve));
  openWarnings();
  release();
  await loading;

  assert.match(page["panel-title"].innerHTML, /Extraction warnings/);
  assert.doesNotMatch(page["panel-body"].innerHTML, /late text/);
  state.snapshot = null;
});
