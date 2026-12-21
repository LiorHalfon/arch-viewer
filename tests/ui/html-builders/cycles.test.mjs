// The cycles panel: each cycle broken into its loops.
import assert from "node:assert/strict";
import { test } from "node:test";

import { cyclesHtml, cyclesTitle, linesAmong, loopKeys, loopText, tanglesIn } from "../../../src/archview/ui/html-builders/cycles.js";

const short = (id) => id.split(".").pop();
const edge = (source, target, count = 1) => ({ source: `s.${source}`, target: `s.${target}`, count });
const edges = [edge("a", "b", 3), edge("b", "a", 2), edge("b", "c"), edge("c", "a", 5), edge("c", "d")];
const view = { cycles: [["s.a", "s.b", "s.c"]], edges };

test("a cycle lists its loops, shortest first, with the imports along each", () => {
  const tangles = tanglesIn(view);
  assert.deepEqual(tangles[0].loops, [["s.a", "s.b"], ["s.a", "s.b", "s.c"]]);
  assert.match(cyclesTitle(tangles), /1 cycle, made of 2 loops/);
  const html = cyclesHtml(tangles, edges, short);
  assert.match(html, /tangle of 3: a, b, c<\/h3>\s+<div class="hint loop-count">2 loops</);
  assert.deepEqual([...html.matchAll(/imports along it: (.*?)</g)].map((m) => m[1]), ["3, 2", "3, 1, 5"]);
  assert.match(html, /data-tangle="0" data-loop="1">\s+<div>a → b → c → a</);
});

test("a tangle with too many loops says it lists the first of them", () => {
  const some = [{ members: ["s.a", "s.b"], loops: [["s.a", "s.b"]], more: true }];
  assert.match(cyclesTitle(some), /made of 1\+ loops/);
  assert.match(cyclesHtml(some, edges, short), /the first 1 loops, shortest first/);
  assert.match(cyclesTitle([{ ...some[0], more: false }]), /1 cycle, made of 1 loop</);
});

test("a loop lights its own lines, a cycle every line among its boxes", () => {
  assert.deepEqual(loopKeys(["s.a", "s.b", "s.c"]), ["s.a>s.b", "s.b>s.c", "s.c>s.a"]);
  assert.deepEqual(linesAmong(edges, new Set(view.cycles[0])), ["s.a>s.b", "s.b>s.a", "s.b>s.c", "s.c>s.a"]);
  assert.equal(loopText(["s.a", "s.b"], short), "a → b → a");
});

test("the cycles panel says what red and orange mean, above Highlight all", () => {
  const html = cyclesHtml(tanglesIn(view), edges, short);
  const sentence = "The boxes are in an order that leaves few imports going up. Those are red, or orange when they also break a rule. Another order can be just as good.";
  assert.ok(html.includes(sentence));
  assert.ok(html.indexOf(sentence) < html.indexOf("Highlight all"));
});
