// The hover cards of a box and of a line.
import assert from "node:assert/strict";
import { test } from "node:test";

import { cardHtml, lineCardHtml } from "../../../src/archview/ui/html-builders/card.js";
import { sampleView } from "../support.mjs";

const short = (id) => id.split(".").pop();
const edge = (fields = {}) => ({ source: "shop.boxing", target: "shop.dough", count: 1, in_cycle: false, violation: false, abstract: false, type_checking: false, rules: [], ...fields });

test("a line's card names the two boxes and its imports", () => {
  const html = lineCardHtml(edge({ count: 3, in_cycle: true }), short);
  assert.match(html, /<div class="t">boxing → dough<\/div>/);
  assert.match(html, /3 imports · in a cycle/);
  assert.match(html, /click for the imports/);
  assert.doesNotMatch(html, /class="rule"/);
});

test("a broken line's card names each rule it breaks and why that matters (ADR 0031)", () => {
  const rules = [
    { rule: "archview.allowed.boxing", reason: "Boxing gets the pizza from the oven." },
    { rule: "archview.forbidden", reason: null },
  ];
  const html = lineCardHtml(edge({ violation: true, rules }), short);
  assert.match(html, /1 import · breaks a rule/);
  assert.match(html, /<div class="rule">\[archview\.allowed\.boxing\]<\/div><div class="why">Boxing gets the pizza from the oven\.<\/div>/);
  assert.match(html, /<div class="rule">\[archview\.forbidden\]<\/div>(?!<div class="why">)/);
});

test("a reason is text, never markup", () => {
  const html = lineCardHtml(edge({ violation: true, rules: [{ rule: "r", reason: "<b>a</b> & b" }] }), short);
  assert.match(html, /&lt;b&gt;a&lt;\/b&gt; &amp; b/);
});

test("a planned line says it will be added; a removed one, that it will be removed", () => {
  assert.match(lineCardHtml(edge({ planned: true }), short), /1 import · planned, will be added/);
  const gone = lineCardHtml(edge({ removing: true, violation: true, rules: [{ rule: "r", reason: "x" }] }), short);
  assert.match(gone, /1 import · will be removed/);
  assert.doesNotMatch(gone, /class="rule"/);
});

test("a why of several lines keeps its line breaks in the card", () => {
  const reason = "boxing changes when A.\ndough changes when B.\nWith this import, boxing may have to change when B.";
  const html = lineCardHtml(edge({ violation: true, rules: [{ rule: "r", reason }] }), short);
  assert.ok(html.includes(`<div class="why">${reason}</div>`));
});

const leads = { rule: "archview.forbidden", reason: null, from: "api", to: "db", chain: ["shop.api.routes", "shop.billing.invoice", "shop.db.session"] };

test("a line that starts a chain to a forbidden place says where it leads (ADR 0035)", () => {
  const html = lineCardHtml(edge({ violation: true, rules: [leads] }), short);
  assert.ok(html.includes('<div class="rule">[archview.forbidden]</div><div class="chain">api leads to db: routes → invoice → session</div>'));
});

test("a line's card says what kind of import it is, under its ids when no names are given", () => {
  const bare = edge({ abstract: true, type_checking: true, rules: undefined });
  const html = lineCardHtml(bare);
  assert.match(html, /shop\.boxing → shop\.dough/);
  assert.match(html, /1 import · to an abstraction · for type checking only</);
});

test("a box's card says what it is, its imports each way and what a click does", () => {
  const view = sampleView();
  const [app, core, api] = view.nodes;
  const words = (node, drag) => cardHtml(node, view, drag).replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim();
  assert.equal(words(app, true), "app package, 2 modules · layer 0 imports 2 boxes · 5 imports imported by 0 boxes · 0 imports instability 1.00 abstractness 0.00 distance 0.50 main sequence click to open · drag to move · shift-click for details");
  assert.match(words(api), /^api abstract module · layer 1 .* click for source · shift-click for details$/);
  assert.match(cardHtml({ ...core, instability: null, zone: "new" }, view), /width:0%"><\/i><\/span><span>–<.*zone-new">new</s);
  assert.equal(words({ ...api, kind: "external" }), "api third-party package imports 0 boxes · 0 imports imported by 1 box · 4 imports click for details");
});

test("a line that goes up says so, another line in a tangle keeps the short form", () => {
  assert.match(lineCardHtml(edge({ in_cycle: true, against: true }), short), /1 import · in a cycle, against the flow/);
  assert.doesNotMatch(lineCardHtml(edge({ in_cycle: true }), short), /against/);
});
