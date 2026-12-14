import assert from "node:assert/strict";
import { test } from "node:test";

import { lit, neighbours, reach } from "../../src/archview/ui/focus.js";
import { edgeKey } from "../../src/archview/ui/layout.js";

// a -> b -> c, a -> c, d -> a
const lines = [["a", "b"], ["b", "c"], ["a", "c"], ["d", "a"]].map(([source, target]) => ({ source, target }));
const on = (result) => [...result.lines].filter(([, c]) => c.related).map(([k]) => k).sort();

test("a hovered box lights its own lines and the boxes at their ends, coloured by direction", () => {
  const result = lit(lines, new Set(["a"]));
  assert.deepEqual(on(result), [edgeKey("a", "b"), edgeKey("a", "c"), edgeKey("d", "a")].sort());
  assert.deepEqual([...result.boxes].sort(), ["a", "b", "c", "d"]);
  assert.deepEqual(result.lines.get(edgeKey("a", "b")), { related: true, out: true, in: false });
  assert.deepEqual(result.lines.get(edgeKey("d", "a")), { related: true, out: false, in: true });
  assert.deepEqual(result.lines.get(edgeKey("b", "c")), { related: false, out: false, in: false });
});

test("a strict group lights only the lines between its boxes", () => {
  const result = lit(lines, new Set(["a", "b"]), { strict: true, root: "a" });
  assert.deepEqual(on(result), [edgeKey("a", "b")]);
  assert.deepEqual([...result.boxes].sort(), ["a", "b"]);
  assert.equal(result.lines.get(edgeKey("a", "c")).out, true);  // the root's lines keep their direction
});

test("a loop lights the lines it names, not a line across it", () => {
  const loop = new Set([edgeKey("a", "b"), edgeKey("b", "c")]);
  const result = lit(lines, new Set(["a", "b", "c"]), { strict: true, edges: loop });
  assert.deepEqual(on(result), [...loop].sort());
});

test("one box pinned without strict still lights its neighbours", () => {
  const result = lit(lines, new Set(["c"]), { strict: false, root: "c" });
  assert.deepEqual([...result.boxes].sort(), ["a", "b", "c"]);
});

test("what a box reaches, and what reaches it, include the box", () => {
  assert.deepEqual([...reach(lines, "b", true)].sort(), ["b", "c"]);
  assert.deepEqual([...reach(lines, "c", false)].sort(), ["a", "b", "c", "d"]);
  assert.deepEqual([...reach(lines, "d", false)], ["d"]);
});

test("neighbours are one line away either way", () => {
  assert.deepEqual([...neighbours(lines, "a")].sort(), ["a", "b", "c", "d"]);
  assert.deepEqual([...neighbours(lines, "d")].sort(), ["a", "d"]);
});
