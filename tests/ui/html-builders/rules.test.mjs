// What the Rules panel says about each kind of problem, and how it sums up a report.
import assert from "node:assert/strict";
import { test } from "node:test";

import { rulesHtml } from "../../../src/archview/ui/html-builders/rules.js";

const short = (id) => id.split(".").pop();
const step = (importer, imported, line) => ({ importer, imported, file: `${importer}.py`, line, text: `import ${imported}` });
const routes = [step("api.routes", "billing", 1), step("billing", "db", 2)];
const users = [step("api.users", "web", 3), step("web", "billing", 4), step("billing", "db", 2)];
const problem = (fields) => ({ kind: "forbidden", rule: "archview.forbidden", components: ["api", "db"], count: 1, fails: true, baselined: 0, reason: null, hint: "cut it", imports: [routes[0]], ...fields });
const report = (problems, fields) => ({ components: ["api", "db"], problems, unused_allowances: [], warnings: [], scopes: [], ...fields });

const written = (fields) => rulesHtml(report([problem(fields)]), "archview.toml", short);
const places = (html) => [...html.matchAll(/class="where">(\S+) /g)].map((m) => m[1]);
const heads = (html) => [...html.matchAll(/class="head">(.*?)<\/div>/g)].map((m) => m[1]);

test("a chain is listed step by step, then the other imports that lead there (ADR 0035)", () => {
  const { body, lists } = written({ count: 2, imports: [routes[0], users[0]], chains: [routes, users] });

  assert.match(body, /archview\.forbidden · indirect, 2 imports lead there/);
  assert.deepEqual(places(body), ["api.routes.py:1", "billing.py:2", "api.users.py:3"]);
  assert.match(body, /1 more import leads there/);
  assert.deepEqual(lists, [routes, [users[0]]], "a row's data-p and data-n lead back to its import");
});

test("one chain has no list of others", () => {
  const { body } = written({ chains: [routes] });

  assert.match(body, /indirect, 1 import leads there/);
  assert.doesNotMatch(body, /more import/);
});

test("a problem with direct imports lists them, the first twenty", () => {
  assert.match(written({}).body, /archview\.forbidden · 1 import</);
  assert.deepEqual(places(written({}).body), ["api.routes.py:1"]);
  const many = Array.from({ length: 25 }, (_, i) => step("a", "b", i + 1));
  assert.equal(places(written({ count: 25, imports: many }).body).length, 20);
});

test("what fails comes first, and the rest says why it does not", () => {
  const { title, body } = rulesHtml(report([
    problem({ fails: false }),
    problem({ fails: false, baselined: 2, count: 2 }),
    problem({ kind: "cycle", components: ["shop.cart", "shop.receipt"], count: 2, imports: [] }),
  ]), "archview.toml", short);

  assert.deepEqual(heads(body), ["cycle: cart → receipt → cart", "forbidden: api → db (reported only)", "forbidden: api → db (known)"]);
  assert.match(body, /archview\.forbidden · 2 edges</);
  assert.match(body, /2 imports · 2 in the baseline</);
  assert.match(title, /1 failing problem<\/h2><div class="sub">archview\.toml · 2 components</);
});

test("a project's count includes the rules files inside it, which get a section each", () => {
  const inner = report([problem({})], { project: "shop.orders", rules: "orders/archview.toml" });
  const { title, body } = rulesHtml(report([], { scopes: [inner], warnings: [{ message: "<w>" }], unused_allowances: [{ from: "a", to: "b" }] }), "archview.toml", short);

  assert.match(title, /1 failing problem/);
  assert.match(body, /Allowed but unused<\/h3><ul class="links"><li>a → b</);
  assert.match(body, /Warnings<\/h3><ul class="links"><li>&lt;w&gt;</);
  assert.match(body, /shop\.orders<\/h3><div class="sub">orders\/archview\.toml · 2 components</);
  assert.doesNotMatch(body, /No problems/);
});

test("a workspace's report has the rules between its packages, then each package's (ADR 0012)", () => {
  const core = { ...report([problem({})]), package: "core" };
  const { title, body, lists } = rulesHtml({ between: report([]), packages: [core, { ...report([]), package: "app", scopes: undefined }] }, "archview.toml", short);

  assert.match(title, /1 failing problem<\/h2><div class="sub">archview\.toml · 2 packages</);
  assert.deepEqual([...body.matchAll(/class="group">(.*?)</g)].map((m) => m[1]), ["Between packages", "core", "app"]);
  assert.equal(body.split("No problems.").length - 1, 2);
  assert.equal(lists.length, 1);
});

test("nothing wrong passes", () => {
  const { title, body } = rulesHtml(report([]), "archview.toml", short);
  assert.match(title, /Rules pass/);
  assert.equal(body, '<p class="hint">No problems.</p>');
});
