// What the side panel writes for imports, a line, a file and the extraction warnings.
import assert from "node:assert/strict";
import { test } from "node:test";

import { importItems, lineHtml, lineTitle, sourceHtml, sourceTitle, warningsHtml } from "../../../src/archview/ui/html-builders/source.js";

const short = (id) => id.split(".").pop();
const unread = { kind: "unreadable_file", file: "shop/old.py", line: 1, text: "print 1", target: "not <valid> Python 3" };
const dynamic = { kind: "dynamic_import", file: "shop/old.py", line: 2, text: "import_module(x)", target: null };
const unresolved = { kind: "unresolved_import", file: "shop/old.py", line: 3, text: "import './x'", target: "./x" };
const source = (fields) => ({ file: "shop/old.py", text: "a\nb\nc\n", abstract: false, imports: [], warnings: [], ...fields });
const found = (html, pattern) => [...html.matchAll(pattern)].map((m) => m[1]);

test("a line's badge says when it goes up, and another line in a tangle keeps the short word", () => {
  const edge = { source: "shop.a", target: "shop.b", count: 1, imports: [], in_cycle: true, against: false };
  assert.match(lineTitle(edge, short), /<span class="badge">cycle<\/span>/);
  assert.match(lineTitle({ ...edge, against: true }, short), /<span class="badge">in a cycle, against the flow<\/span>/);
});

test("the warnings list says why a file could not be read, and what that costs", () => {
  const html = warningsHtml([unread, dynamic, { ...dynamic, target: "x.y" }, unresolved]);

  assert.deepEqual(found(html, /class="target">(.*?)<\/div>/g), [
    "not &lt;valid&gt; Python 3; its imports are missing",
    "target not a literal",
    "target x.y",
    "could not resolve ./x",
  ]);
});

test("the mark beside a source line says what is wrong with it", () => {
  const html = sourceHtml(source({ warnings: [unread, dynamic, unresolved] }), null, "python", "");

  assert.deepEqual(found(html, /title="(.*?)">\d+⚠/g), [
    "unreadable file: not &lt;valid&gt; Python 3",
    "dynamic import: not followed",
    "unresolved import: not resolved",
  ]);
});

test("a source has a number per line, and marks its imports and the line it was opened at", () => {
  const imports = [{ line: 1, imported: "os", violation: false }, { line: 2, imported: "db", violation: true }, { line: 2, imported: "re", violation: false }];
  const html = sourceHtml(source({ imports }), 3, "python", "<b>code</b>");

  assert.deepEqual(found(html, /data-line="(\d)"/g), ["1", "2"]);
  assert.match(html, /title="imports db \(breaks a rule\)\nimports re \(click to open\)">2</);
  assert.match(html, /<span>3<\/span><\/div>/);
  assert.deepEqual(found(html, /class="mark (.*?)"/g), ["", "target", "target"]);
  assert.match(html, /language-python"><b>code<\/b></);
  const numbers = (text) => found(sourceHtml(source({ text }), null, "python", ""), /<span>(\d)<\/span>/g).length;
  assert.deepEqual(["", "a", "a\n", "a\n\n"].map(numbers), [0, 1, 1, 2]);
});

test("a source is headed by its name, file and line", () => {
  assert.equal(sourceTitle(source({}), "old", null), '<h2>old</h2><div class="sub">shop/old.py</div>');
  assert.equal(sourceTitle(source({ abstract: true }), "old", 4), '<h2>old <span class="badge abs">abstract</span></h2><div class="sub">shop/old.py:4</div>');
});

const imported = { importer: "shop.a", imported: "shop.b", file: "shop/a.py", line: 7, text: "  import b", violation: false, type_checking: false, lazy: false };

test("an import says where it is, and what is special about it", () => {
  const html = importItems([{ ...imported, violation: true, type_checking: true, lazy: true }, imported], false);
  assert.deepEqual(found(html, /class="badge[^"]*">(.*?)</g), ["breaks a rule", "type checking", "inside a function"]);
  assert.deepEqual(found(html, /<li data-n="\d" class="(.*?)"/g), ["violation", ""]);
  assert.match(html, /<div class="text">import b<\/div>/);
  assert.doesNotMatch(html, /class="target"/);
  assert.match(importItems([imported], true), /class="target">shop\.a → shop\.b</);
});

test("a line lists the rules it breaks and why, then its imports; one the plan removes breaks none", () => {
  const rules = [{ rule: "r", reason: "Because." }, { rule: "q", reason: null, from: "api", to: "db", chain: ["shop.a", "shop.b"] }];
  const edge = { source: "shop.a", target: "shop.b", count: 1, violation: true, in_cycle: true, abstract: true, rules, imports: [imported] };
  assert.match(lineTitle(edge, short), /<h2>a → b .*breaks a rule.*cycle.*abstraction.*<\/h2>\s+<div class="sub">1 import</);
  const html = lineHtml(edge, short);
  assert.match(html, /\[r\]<\/div><div class="reason"><b>Why:<\/b> Because\.</);
  assert.match(html, /\[q\]<\/div><div class="chain">api leads to db: a → b</);
  assert.ok(html.indexOf("line-rule") < html.indexOf('class="imports"'));
  assert.doesNotMatch(lineHtml({ ...edge, removing: true }, short), /line-rule/);
  assert.doesNotMatch(lineHtml({ ...edge, rules: undefined }, short), /line-rule/);
});
