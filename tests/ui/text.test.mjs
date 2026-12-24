import assert from "node:assert/strict";
import { test } from "node:test";

import { cycleNote, cycleText, esc, grammarName, inProject, num, parentName, plural, shortName, WARNING_LABELS, warningSummary } from "../../src/archview/ui/text.js";

test("escaping covers the five HTML characters", () => {
  assert.equal(esc(`<a href="x">'&'</a>`), "&lt;a href=&quot;x&quot;&gt;&#39;&amp;&#39;&lt;/a&gt;");
  assert.equal(esc(3), "3");
});

test("plurals and numbers", () => {
  assert.equal(plural(1, "box", "boxes"), "1 box");
  assert.equal(plural(0, "box", "boxes"), "0 boxes");
  assert.equal(plural(2, "cycle"), "2 cycles");
  assert.equal(num(0.5), "0.50");
  assert.equal(num(null), "–");
  assert.equal(num(undefined), "–");
});

test("names inside the project are short; a third-party package keeps its name", () => {
  assert.ok(inProject("shop", "shop", "."));
  assert.ok(inProject("shop.oven", "shop", "."));
  assert.ok(!inProject("shopping.cart", "shop", "."));
  assert.equal(shortName("shop.kitchen.oven", "shop", "."), "oven");
  assert.equal(shortName("networkx", "shop", "."), "networkx");
  assert.equal(shortName("src/app/main.ts", "src", "/"), "main.ts");
});

test("a parent is the id without its last part, and none outside the project", () => {
  assert.equal(parentName("shop.kitchen.oven", "shop", "."), "shop.kitchen");
  assert.equal(parentName("shop", "shop", "."), null);
  assert.equal(parentName("networkx.algorithms", "shop", "."), null);
});

test("a cycle of two reads as a loop, a bigger one as a tangle", () => {
  const short = (id) => id.split(".").pop();
  assert.equal(cycleText(["s.a", "s.b"], short), "a → b → a");
  assert.equal(cycleText(["s.a", "s.b", "s.c"], short), "tangle of 3: a, b, c");
});

test("warnings are counted by kind, in name order", () => {
  const warnings = [{ kind: "unresolved_import" }, { kind: "dynamic_import" }, { kind: "dynamic_import" }, { kind: "odd_thing" }];
  assert.equal(warningSummary(warnings), "2 dynamic imports · 1 odd thing · 1 unresolved import");
  assert.equal(warningSummary([]), "");
});

test("a file that could not be read has words of its own", () => {
  assert.equal(WARNING_LABELS.unreadable_file, "unreadable file");
  assert.equal(warningSummary([{ kind: "unreadable_file" }, { kind: "unreadable_file" }]), "2 unreadable files");
});

test("a language the page has never heard of gets the grammar its extension names", () => {
  assert.equal(grammarName("cmd/main.go"), "go");
  assert.equal(grammarName("src/lib.RS"), "rs");
  assert.equal(grammarName("pkg/types.pyi"), "python");
});

test("the grammar follows the file's extension, Python by default", () => {
  assert.equal(grammarName("src/app.tsx"), "typescript");
  assert.equal(grammarName("lib/x.MJS"), "javascript");
  assert.equal(grammarName("pkg/mod.py"), "python");
  assert.equal(grammarName(null), "python");
});

test("the note under the map counts the lines that go up inside one tangle", () => {
  const short = (id) => id.split(".").pop();
  const up = (source, target) => ({ source, target, against: true });
  const edges = [up("s.a", "s.b"), up("s.c", "s.a"), { source: "s.a", target: "s.c", against: false }, up("s.y", "s.z")];  // the last one is of another tangle
  assert.equal(cycleNote(["s.a", "s.b", "s.c"], edges, short), "tangle of 3 (2 lines go up, in red): a, b, c");
  assert.equal(cycleNote(["s.a", "s.b", "s.c"], [up("s.a", "s.b")], short), "tangle of 3 (1 line goes up, in red): a, b, c");
  assert.equal(cycleNote(["s.a", "s.b"], edges, short), "a → b → a");
});

test("a line that goes up to a published component is counted in its package's tangle", () => {
  const edges = [
    { source: "core", target: "web", against: false },
    { source: "web", target: "plugin", against: false },
    { source: "plugin", target: "core.ports", against: true },
  ];
  assert.equal(cycleNote(["core", "plugin", "web"], edges, (id) => id), "tangle of 3 (1 line goes up, in red): core, plugin, web");
});

test("the note calls a line that goes up and breaks a rule orange, as the map draws it", () => {
  const up = (source, target, violation = false) => ({ source, target, against: true, violation });
  const note = (...edges) => cycleNote(["a", "b", "c"], edges, (id) => id);
  assert.equal(note(up("a", "b", true)), "tangle of 3 (1 line goes up, in orange): a, b, c");
  assert.equal(note(up("a", "b", true), up("c", "a")), "tangle of 3 (2 lines go up, in red or orange): a, b, c");
  assert.equal(note(up("a", "b", true), up("c", "a", true)), "tangle of 3 (2 lines go up, in orange): a, b, c");
  // a broken rule on a line that points down changes nothing
  const down = { source: "b", target: "c", against: false, violation: true };
  assert.equal(note(up("a", "b"), up("c", "a"), down), "tangle of 3 (2 lines go up, in red): a, b, c");
});
