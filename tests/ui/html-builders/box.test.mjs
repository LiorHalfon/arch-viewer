// A box's details, and the metrics table.
import assert from "node:assert/strict";
import { test } from "node:test";

import { boxHtml, boxTitle, metricsTable, tableTitle } from "../../../src/archview/ui/html-builders/box.js";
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
