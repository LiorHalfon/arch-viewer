// The Rules panel's wording for a rule broken through other code (ADR 0035), read from
// what it writes into a page that is only as real as the panel needs.
import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { openRules } from "../../src/archview/ui/report.js";
import { state } from "../../src/archview/ui/state.js";

const step = (importer, imported, line) => ({ importer, imported, file: `${importer}.py`, line, text: `import ${imported}` });
const routes = [step("api.routes", "billing", 1), step("billing", "db", 2)];
const users = [step("api.users", "web", 3), step("web", "billing", 4), step("billing", "db", 2)];
const problem = { kind: "forbidden", rule: "archview.forbidden", components: ["api", "db"], count: 1, fails: true, baselined: 0, reason: null, hint: "cut it", imports: [routes[0]] };
const report = (fields) => ({ components: ["api", "db"], problems: [{ ...problem, ...fields }], unused_allowances: [], warnings: [], scopes: [] });

let page;

beforeEach(() => {
  page = {};
  const element = () => ({ classList: { add() {}, remove() {} }, querySelectorAll: () => [] });
  globalThis.document = { getElementById: (id) => (page[id] ??= element()), querySelectorAll: () => [] };
  state.project = { project: "shop", separator: ".", language: "python", rules: "archview.toml", warnings: [] };
});

async function rulesPanel(fields) {
  globalThis.fetch = async () => Response.json(report(fields));
  await openRules();
  return page["panel-body"].innerHTML;
}

const places = (html) => [...html.matchAll(/class="where">(\S+) /g)].map((m) => m[1]);

test("a chain is listed step by step, then the other imports that lead there", async () => {
  const html = await rulesPanel({ count: 2, imports: [routes[0], users[0]], chains: [routes, users] });

  assert.match(html, /archview\.forbidden · indirect, 2 imports lead there/);
  assert.deepEqual(places(html), ["api.routes.py:1", "billing.py:2", "api.users.py:3"]);
  assert.match(html, /1 more import leads there/);
});

test("one chain has no list of others", async () => {
  const html = await rulesPanel({ chains: [routes] });

  assert.match(html, /indirect, 1 import leads there/);
  assert.doesNotMatch(html, /more import/);
});

test("a problem with direct imports reads as before", async () => {
  const html = await rulesPanel({});

  assert.match(html, /archview\.forbidden · 1 import</);
  assert.deepEqual(places(html), ["api.routes.py:1"]);
});

test("the cycles panel says what red and orange mean, above Highlight all", async () => {
  const { openCycles } = await import("../../src/archview/ui/report.js");
  state.view = { root: "shop", nodes: [], edges: [], cycles: [["shop.a", "shop.b", "shop.c"]] };
  openCycles();
  const html = page["panel-body"].innerHTML;
  const sentence = "The boxes are in an order that leaves few imports going up. Those are red, or orange when they also break a rule. Another order can be just as good.";

  assert.ok(html.includes(sentence));
  assert.ok(html.indexOf(sentence) < html.indexOf("Highlight all"));
});

test("a loop through a component a package publishes is counted, with its imports", async () => {
  // A workspace whose core publishes `ports`: plugin's line lands on that box, drawn
  // inside core, yet the cycle is between the packages (ADR 0013).
  const { openCycles } = await import("../../src/archview/ui/report.js");
  const box = (id, parent = null) => ({ id, name: id.split(".").pop(), kind: "package", parent });
  const line = (source, target, count) => ({ source, target, count, in_cycle: true, imports: [] });
  state.view = {
    root: "ws",
    nodes: [box("core"), box("plugin"), box("core.ports", "core")],
    edges: [line("core", "plugin", 1), line("plugin", "core.ports", 2)],
    cycles: [["core", "plugin"]],
  };
  openCycles();

  assert.match(page["panel-title"].innerHTML, /1 cycle, made of 1 loop</);
  const html = page["panel-body"].innerHTML;
  assert.match(html, /core → plugin → core<\/div>/);
  assert.match(html, /imports along it: 1, 2</);
});
