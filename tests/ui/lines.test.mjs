import assert from "node:assert/strict";
import { test } from "node:test";

import { lit } from "../../src/archview/ui/focus.js";
import { edgeKey } from "../../src/archview/ui/layout.js";
import { FEW_LINES, quietLines, stillHidden, stripText, switchText, switchTitle } from "../../src/archview/ui/lines.js";
import { edge } from "./support.mjs";

const implied = (source, target, fields = {}) => edge(source, target, 1, { main: false, ...fields });
// `total` lines: the ones given, then main lines between boxes of their own.
const viewOf = (total, lines) => ({
  edges: [...lines, ...Array.from({ length: total - lines.length }, (_, i) => edge(`from${i}`, `to${i}`, 1))],
});
const keys = (set) => [...set].sort();

test("a view of 30 lines hides none", () => {
  assert.equal(FEW_LINES, 30);
  assert.equal(quietLines(viewOf(30, [implied("a", "c"), implied("a", "d")])).size, 0);
  assert.equal(quietLines({ edges: [] }).size, 0);
});

test("a bigger view hides the implied lines only", () => {
  const up = edge("d", "a", 1, { main: false, against: true, in_cycle: true });
  const view = viewOf(31, [implied("a", "c"), up, implied("a", "d", { in_cycle: true, abstract: true })]);
  assert.deepEqual(keys(quietLines(view)), [edgeKey("a", "c"), edgeKey("a", "d")]);
});

test("broken rules and a plan's lines are never hidden", () => {
  const always = [
    implied("a", "broken", { violation: true }),
    implied("a", "planned", { planned: true }),
    implied("a", "removed", { removing: true }),
    implied("a", "grows", { imports: [{ line: 1 }, { line: 2, planned: true }] }),
    implied("a", "shrinks", { imports: [{ line: 1 }, { line: 2, removing: true }] }),
  ];
  const plain = implied("a", "plain", { imports: [{ line: 1 }, { line: 2 }] });
  assert.deepEqual(keys(quietLines(viewOf(31, [...always, plain]))), [edgeKey("a", "plain")]);
});

test("every line on request", () => {
  assert.equal(quietLines(viewOf(31, [implied("a", "c")]), true).size, 0);
});

test("the switch says what it does, or is not there", () => {
  const big = viewOf(118, Array.from({ length: 71 }, (_, i) => implied("a", `b${i}`)));
  assert.equal(switchText(big, false), "71 hidden");
  assert.equal(switchText(big, true), "showing all");
  const small = viewOf(30, [implied("a", "c")]);
  assert.equal(switchText(small, false), null);
  assert.equal(switchText(small, true), null);
  assert.equal(switchText(viewOf(31, []), true), null, "a bigger view with no implied line");
});

test("the strip's words and button say the state and the way out, or are not there", () => {
  const big = viewOf(298, Array.from({ length: 206 }, (_, i) => implied("a", `b${i}`)));
  assert.deepEqual(stripText(big, false), { words: "206 of 298 dependencies hidden", button: "Show all" });
  assert.deepEqual(stripText(big, true), { words: "Showing all 298 dependencies", button: "Hide 206" });
  for (const every of [false, true]) assert.equal(stripText(viewOf(30, [implied("a", "c")]), every), null);
  assert.notEqual(switchTitle(true), switchTitle(false));
});

test("a pinned focus and the open line are not hidden", () => {
  const view = viewOf(40, [implied("a", "c"), implied("a", "d"), implied("b", "d")]);
  const [ac, ad, bd] = [edgeKey("a", "c"), edgeKey("a", "d"), edgeKey("b", "d")];
  const quiet = quietLines(view);
  const { lines } = lit(view.edges, new Set(["a", "c"]), { strict: true });
  assert.deepEqual(keys(stillHidden(quiet)), [ac, ad, bd]);
  assert.deepEqual(keys(stillHidden(quiet, lines)), [ad, bd]);
  assert.deepEqual(keys(stillHidden(quiet, null, bd)), [ac, ad]);
  assert.deepEqual(keys(stillHidden(quiet, lines, bd)), [ad]);
  assert.deepEqual(keys(quiet), [ac, ad, bd], "the set it was given stays as it was");
});

test("a pinned loop brings back the implied lines it runs along", () => {
  const view = viewOf(40, [implied("a", "c"), implied("a", "d")]);
  const loop = new Set([edgeKey("a", "c")]);
  const { lines } = lit(view.edges, new Set(["a", "c", "d"]), { strict: true, edges: loop });
  assert.deepEqual(keys(stillHidden(quietLines(view), lines)), [edgeKey("a", "d")]);
});
