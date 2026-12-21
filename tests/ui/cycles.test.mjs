import assert from "node:assert/strict";
import { test } from "node:test";

import { loopSteps, loopsIn, tangleLines } from "../../src/archview/ui/cycles.js";

const edges = (...pairs) => pairs.map((p) => { const [source, target] = p.split(">"); return { source, target }; });

test("two boxes that import each other are one loop", () => {
  assert.deepEqual(loopsIn(["b", "a"], edges("a>b", "b>a")), { loops: [["a", "b"]], more: false });
});

test("a tangle breaks into its loops, shortest first, each from its first name", () => {
  // a real backend's services tangle
  const members = ["auth", "billing", "catalog", "orders", "search", "shipping"];
  const tangle = edges(
    "auth>orders", "orders>catalog", "catalog>auth", "auth>shipping", "billing>orders",
    "catalog>billing", "search>orders", "shipping>catalog", "shipping>orders", "shipping>search",
    "orders>users", "users>orders",  // outside the tangle: not its loops
  );
  assert.deepEqual(loopsIn(members, tangle).loops, [
    ["auth", "orders", "catalog"],
    ["auth", "shipping", "catalog"],
    ["billing", "orders", "catalog"],
    ["auth", "shipping", "orders", "catalog"],
    ["auth", "shipping", "search", "orders", "catalog"],
  ]);
});

test("a big tangle lists the first loops and says there are more", () => {
  // every box imports every other: 4 boxes have 20 loops
  const members = ["a", "b", "c", "d"];
  const all = members.flatMap((s) => members.filter((t) => t !== s).map((t) => ({ source: s, target: t })));
  assert.equal(loopsIn(members, all, 100).loops.length, 20);
  const first = loopsIn(members, all, 7);
  assert.equal(first.loops.length, 7);
  assert.equal(first.more, true);
  assert.deepEqual(first.loops.map((loop) => loop.length), [2, 2, 2, 2, 2, 2, 3], "the six pairs come first");
});

// A workspace whose core publishes `ports` and `model` (ADR 0013): those boxes are drawn
// inside core, and a line from plugin lands on one of them, or on core itself when it
// reaches a part core keeps private.
const box = (id, parent = null) => ({ id, parent });
const nodes = [box("core"), box("plugin"), box("web"), box("core.model", "core"), box("core.ports", "core")];
const drawn = [
  { source: "core", target: "plugin", count: 1 },
  { source: "plugin", target: "core", count: 1 },
  { source: "plugin", target: "core.ports", count: 2 },
  { source: "plugin", target: "web", count: 1 },  // leaves the tangle
  { source: "web", target: "core.model", count: 1 },  // ditto
];

test("a line to a box drawn inside a member is a line to that member", () => {
  const lines = tangleLines(["core", "plugin"], drawn, nodes);

  assert.deepEqual(lines, [
    { source: "core", target: "plugin", drawn: drawn[0] },
    { source: "plugin", target: "core", drawn: drawn[1] },
    { source: "plugin", target: "core", drawn: drawn[2] },
  ]);
  assert.deepEqual(loopsIn(["core", "plugin"], lines).loops, [["core", "plugin"]]);
});

test("each step of a loop has the lines drawn for it", () => {
  const lines = tangleLines(["core", "plugin"], drawn, nodes);

  assert.deepEqual(loopSteps(["core", "plugin"], lines), [[drawn[0]], [drawn[1], drawn[2]]]);
});
