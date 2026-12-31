// A box's details, and the metrics table.
import assert from "node:assert/strict";
import { test } from "node:test";

import { boxHtml, boxTitle, metricsTable, tableTitle } from "../../../src/archkeep/ui/html-builders/box.js";
import { sampleView } from "../support.mjs";

const short = (id) => id.split(".").pop();
const { nodes: [app, core, api], edges } = sampleView();
const acts = (html) => [...html.matchAll(/data-act="(.*?)"/g)].map((m) => m[1]);

test("a package can be opened, a module read, and a planned module neither", () => {
  assert.deepEqual(acts(boxHtml(app, edges, short)), ["open", "neighbours", "reaches", "reached"]);
  assert.deepEqual(acts(boxHtml(api, edges, short)), ["source", "neighbours", "reaches", "reached"]);
  const planned = boxHtml({ ...api, planned: true, note: "Soon <here>." }, edges, short);
  assert.deepEqual(acts(planned), ["neighbours", "reaches", "reached"]);
  assert.match(planned, /Planned, not built yet\. Soon &lt;here&gt;\.<\/p>/);
  assert.match(boxHtml({ ...api, planned: true }, edges, short), /Planned, not built yet\.<\/p>/);
});

test("the lines each way are listed with what is special about them", () => {
  const marked = [{ ...edges[0], violation: true, planned: true }, { ...edges[1], removing: true }];
  const [, on, by] = boxHtml(app, marked, short).split("<h3>");
  assert.match(on, /^Depends on<\/h3>.*>api <span class="n">\(4\)<\/span> .*rule.*will be added.*>core <span class="n">\(1\)<\/span> .*will be removed/);
  assert.match(by, /^Depended on by<\/h3><p class="hint">none</);
});

test("a zone to look at is marked, and a third-party box has no metrics", () => {
  assert.match(boxHtml(core, edges, short), /<dd><span class="zone zone-pain">zone of pain<\/span><\/dd>/);
  assert.match(boxHtml(app, edges, short), /<dt>Zone<\/dt><dd>main sequence<\/dd>/);
  assert.doesNotMatch(boxHtml({ ...api, kind: "external" }, edges, short), /Instability/);
  assert.match(boxTitle({ ...api, in_cycle: true }), /<h2>api .*abstract.*cycle.*<\/h2><div class="sub">core\.api</);
});

test("instability says what it was counted from, over the whole project", () => {
  const panel = (fields) => boxHtml({ ...core, ...fields }, edges, short);
  assert.match(panel({ instability: 0.524, ca: 10, ce: 11 }), /<dt>Instability I<\/dt><dd>0\.52 <span class="hint">imports 11 modules, imported by 10, in the whole project<\/span><\/dd>/);
  assert.match(panel({ instability: 1, ca: 0, ce: 1 }), /imports 1 module, imported by 0,/);
  assert.match(panel({ instability: null }), /<dt>Instability I<\/dt><dd>–<\/dd>/);
});

const order = (html) => [...html.matchAll(/<tr data-id="(.*?)"/g)].map((m) => m[1]);

test("the table sorts by a column either way, then by name, and leaves third-party boxes out", () => {
  const nodes = [core, { ...app, instability: null }, api, { ...api, id: "os", kind: "external" }];
  assert.deepEqual(order(metricsTable(nodes, "name", false)), ["core.api", "app", "core"]);
  assert.deepEqual(order(metricsTable(nodes, "instability", true)), ["core.api", "core", "app"]);
  assert.deepEqual(order(metricsTable(nodes, "instability", false)), ["app", "core.api", "core"]);
  assert.match(metricsTable(nodes, "distance", true), />D ▾<\/th>/);
  assert.match(metricsTable(nodes, "distance", false), />D ▴<\/th>/);
  assert.match(tableTitle("<shop>"), /&lt;shop&gt;/);
});

const heads = (html) => [...html.matchAll(/<th data-k="(.*?)">(.*?)<\/th>/g)].map((m) => `${m[1]}: ${m[2]}`);
const cells = (html) => [...html.matchAll(/<td>(.*?)<\/td>/g)].map((m) => m[1]);
const cart = { ...core, name: "cart", fan_in: 4, fan_out: 0, ca: 3, ce: 1, instability: 0.25 };

test("the table counts what instability counts, modules over the whole project", () => {
  const html = metricsTable([cart, { ...cart, id: "tax", name: "tax", ca: 9 }], "ca", true);
  assert.deepEqual(heads(html).slice(0, 4), ["name: Box", "ca: Ca ▾", "ce: Ce", "instability: I"]);
  assert.deepEqual(cells(html).slice(0, 4), ["tax", "9", "1", "0.25"]);
  assert.match(html, /<\/table><p class="hint">I = Ce ÷ \(Ca \+ Ce\)\. Ca counts the modules that import a box, and Ce the modules it imports, in the whole project\.<\/p>$/);
});

test("between a workspace's packages, which have no instability, it counts the imports", () => {
  const html = metricsTable([{ ...cart, instability: null }], "name", false, true);
  assert.deepEqual(heads(html).slice(0, 4), ["name: Box ▴", "fan_in: In", "fan_out: Out", "instability: I"]);
  assert.deepEqual(cells(html).slice(0, 4), ["cart", "4", "0", "–"]);
  assert.match(html, /<\/table><p class="hint">In and Out count the imports from and to the other packages\.<\/p>$/);
});

test("a box with nothing to measure says so and shows no numbers", () => {
  const orderPy = { ...core, id: "t.order", kind: "module", instability: 0, abstractness: null, distance: null, zone: "unmeasured" };
  assert.match(boxHtml(orderPy, [], short), /<dt>Abstractness A<\/dt><dd>–<\/dd>\s*<dt>Distance D<\/dt><dd>–<\/dd>\s*<dt>Zone<\/dt><dd>nothing to measure<\/dd>/);
  assert.match(metricsTable([orderPy], "distance", true), /<td>0\.00<\/td><td>–<\/td><td>–<\/td>\s*<td><span class="zone zone-unmeasured">nothing to measure</);
});
