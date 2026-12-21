// The cycles panel: each cycle broken into its loops.
import assert from "node:assert/strict";
import { test } from "node:test";

import { allFocus, cyclesHtml, cyclesTitle, loopFocus, loopText, tangleFocus, tanglesIn } from "../../../src/archview/ui/html-builders/cycles.js";

const short = (id) => id.split(".").pop();
const edge = (source, target, count = 1) => ({ source: `s.${source}`, target: `s.${target}`, count });
const edges = [edge("a", "b", 3), edge("b", "a", 2), edge("b", "c"), edge("c", "a", 5), edge("c", "d")];
const box = (id, parent = null) => ({ id, parent });
const view = { cycles: [["s.a", "s.b", "s.c"]], edges, nodes: ["s.a", "s.b", "s.c", "s.d"].map((id) => box(id)) };

test("a cycle lists its loops, shortest first, with the imports along each", () => {
  const tangles = tanglesIn(view);
  assert.deepEqual(tangles[0].loops, [["s.a", "s.b"], ["s.a", "s.b", "s.c"]]);
  assert.match(cyclesTitle(tangles), /1 cycle, made of 2 loops/);
  const html = cyclesHtml(tangles, short);
  assert.match(html, /tangle of 3: a, b, c<\/h3>\s+<div class="hint loop-count">2 loops</);
  assert.deepEqual([...html.matchAll(/imports along it: (.*?)</g)].map((m) => m[1]), ["3, 2", "3, 1, 5"]);
  assert.match(html, /data-tangle="0" data-loop="1">\s+<div>a → b → c → a</);
});

test("a tangle with too many loops says it lists the first of them", () => {
  const some = [{ members: ["s.a", "s.b"], lines: [], loops: [["s.a", "s.b"]], more: true }];
  assert.match(cyclesTitle(some), /made of 1\+ loops/);
  assert.match(cyclesHtml(some, short), /the first 1 loops, shortest first/);
  assert.match(cyclesTitle([{ ...some[0], more: false }]), /1 cycle, made of 1 loop</);
});

const lit = ({ ids, edges }) => ({ ids: [...ids].sort(), edges: [...edges].sort() });

test("a loop lights its own lines, a cycle every line among its boxes", () => {
  const [t] = tanglesIn(view);
  assert.deepEqual(lit(loopFocus(t, ["s.a", "s.b", "s.c"])), { ids: ["s.a", "s.b", "s.c"], edges: ["s.a>s.b", "s.b>s.c", "s.c>s.a"] });
  assert.deepEqual(lit(tangleFocus(t)), { ids: ["s.a", "s.b", "s.c"], edges: ["s.a>s.b", "s.b>s.a", "s.b>s.c", "s.c>s.a"] });
  assert.deepEqual(lit(allFocus(tanglesIn(view))), lit(tangleFocus(t)));
  assert.equal(loopText(["s.a", "s.b"], short), "a → b → a");
});

test("a loop through a component a package publishes is counted, with its imports and its box", () => {
  // A workspace whose core publishes `ports`: plugin's line lands on that box, drawn
  // inside core, yet the cycle is between the packages (ADR 0013).
  const line = (source, target, count) => ({ source, target, count });
  const ws = {
    nodes: [box("core"), box("plugin"), box("core.ports", "core")],
    edges: [line("core", "plugin", 1), line("plugin", "core.ports", 2)],
    cycles: [["core", "plugin"]],
  };
  const tangles = tanglesIn(ws);
  assert.match(cyclesTitle(tangles), /1 cycle, made of 1 loop</);
  const html = cyclesHtml(tangles, (id) => id);
  assert.match(html, /core → plugin → core<\/div>/);
  assert.match(html, /imports along it: 1, 2</);
  const lines = { ids: ["core", "core.ports", "plugin"], edges: ["core>plugin", "plugin>core.ports"] };
  assert.deepEqual(lit(loopFocus(tangles[0], ["core", "plugin"])), lines);
  assert.deepEqual(lit(tangleFocus(tangles[0])), lines);
});

test("the cycles panel says what red and orange mean, above Highlight all", () => {
  const html = cyclesHtml(tanglesIn(view), short);
  const sentence = "The boxes are in an order that leaves few imports going up. Those are red, or orange when they also break a rule. Another order can be just as good.";
  assert.ok(html.includes(sentence));
  assert.ok(html.indexOf(sentence) < html.indexOf("Highlight all"));
});
