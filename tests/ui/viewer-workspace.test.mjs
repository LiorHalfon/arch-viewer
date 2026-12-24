// A workspace (ADR 0012): its packages as boxes, each with a view of its own, and one
// report of the rules between them and inside each.
import assert from "node:assert/strict";
import { test } from "node:test";

import { openViewer, shopAnswers, until } from "./page.mjs";

// The shop as the one real member of a workspace with an empty second one.
const shop = shopAnswers();
const WORKSPACE = { project: "work", separator: "/", language: "typescript", threshold: 0.3 };
const member = (id, fields) => ({ ...shop["view?root=shop"].nodes[0], id, name: id, kind: "package", parent: null, has_children: true, ...fields });
const of = (answers) => Object.fromEntries(Object.entries(answers).map(([key, answer]) => [key.replace(/^(view|tree)\?/, "$1?package=shop&"), answer]));
const imported = { importer: "shop.main", imported: "tools.log", file: "shop/main.py", line: 1, text: "import tools", type_checking: false, lazy: false };
const report = (fields) => ({ components: ["a", "b"], problems: [], warnings: [], unused_allowances: [], ...fields });
const problem = { kind: "not_allowed", rule: "r", components: ["shop", "tools"], count: 1, fails: true, baselined: 0, reason: null, hint: "", imports: [imported] };
const answers = {
  ...of(shop),
  project: { ...shop.project, project: "work", workspace: true, packages: ["shop", "tools"], failing: 1, separator: "/" },
  "view?root=work": { ...WORKSPACE, root: "work", parent: null, cycles: [], edges: [], nodes: [member("shop"), member("tools")], dot: 'digraph "w" { "shop"; "tools"; }' },
  "view?package=tools&root=tools": { ...WORKSPACE, root: "tools", parent: "work", cycles: [], edges: [], nodes: [member("tools.log")], dot: 'digraph "t" { "tools.log"; }' },
  "tree?root=work": { id: "work", name: "work", kind: "package", parent: null, children: [{ id: "shop", name: "shop", kind: "package", children: [] }] },
  "tree?package=shop": shop["tree?root=shop"],
  "tree?package=tools": { id: "tools", name: "tools", kind: "package", children: [{ id: "tools.log", name: "log", kind: "module", children: [] }] },
  "source?module=shop.main&package=shop": { module: "shop.main", file: "shop/main.py", abstract: false, text: "", imports: [], warnings: [] },
  "check?package=shop": report({ scopes: [report({ project: "shop.orders", rules: "orders/archview.toml" })] }),
  check: { between: report({ problems: [problem] }), packages: [{ package: "shop", ...report({ problems: [{ ...problem, fails: false }] }) }, { package: "tools", ...report({ scopes: [report({ project: "tools.x", rules: "x.toml", problems: [problem] })] }) }] },
};
const page = await openViewer({ answers });
const { state } = page;
const at = (root, pkg) => until(() => state.root === root && state.package === pkg, `${pkg} ${root}`);
const type = (text) => { page.find("#finder input").value = text; page.fire("#finder input", "input"); };
const find = async (text) => {
  page.$("finder").querySelector("ul").innerHTML = "";
  page.key("/");
  await until(() => page.find("#finder li"));
  type(text);
  page.key("Enter", {}, page.find("#finder input"));
};

test("the top shows the packages, and a click enters one", async () => {
  assert.equal(page.text("#crumbs"), "work");
  assert.equal(page.all("#crumbs a").length, 0);
  page.click(page.box("shop"));
  await at("shop", "shop");
  assert.equal(page.window.location.hash, "#/shop?package=shop");
  assert.equal(page.text("#crumbs"), "work/shop");
  assert.equal(page.text("#rules"), "Workspace rules: 1 failing");
});

test("inside a package a click goes down in it, and Up leaves it from its top", async () => {
  page.click(page.box("shop.orders"));
  await at("shop.orders", "shop");
  page.click("#up");
  await at("shop", "shop");
  state.view.parent = "work";
  page.click("#up");
  await at("work", null);
  assert.equal(page.window.location.hash, "#/work");
});

test("the top's rules are those between packages, then each package's", async () => {
  page.click("#rules");
  await until(() => /failing/.test(page.text("#panel-title")));
  assert.equal(page.text("#panel-title h2"), "2 failing problems");
  assert.match(page.text("#panel-title .sub"), /2 packages$/);
  assert.deepEqual(page.all("#panel h3.group").map(page.text), ["Between packages", "shop", "tools", "tools.x"]);
  assert.equal(page.all("#panel .imports").length, 3);
});

test("the metrics table counts imports between packages, and modules inside one", async () => {
  const heads = () => page.all("#panel th").map(page.text).slice(1, 3);
  await page.visit("#/work");
  page.click("#metrics-table");
  assert.deepEqual(heads(), ["In", "Out"]);
  await page.visit("#/shop?package=shop");
  page.click("#metrics-table");
  assert.deepEqual(heads(), ["Ca", "Ce"]);
});

test("inside a package the rules are its own", async () => {
  await page.visit("#/shop?package=shop");
  page.$("panel-title").innerHTML = "";
  page.click("#rules");
  await until(() => page.text("#panel-title"));
  assert.equal(page.text("#panel-title h2"), "Rules pass");
  assert.equal(page.requests.at(-1).path, "/api/check?package=shop");
});

test("a source is asked for with its package", async () => {
  await page.visit("#/shop?package=shop");
  page.click(page.box("shop.main"));
  await until(() => page.find("#panel .source"));
  assert.equal(page.text("#panel-title .sub"), "shop/main.py");
});

test("quick find at the top searches every package", async () => {
  await page.visit("#/work");
  await find("log");
  await at("tools", "tools");
  assert.equal(page.window.location.hash, "#/tools?package=tools");
  assert.ok(page.box("tools.log").classList.contains("flash"), "found inside its package");

  await page.visit("#/work");
  await find("tools");
  await until(() => page.window.location.hash === "#/work");
  assert.ok(page.box("tools").classList.contains("flash"), "a package is a box at the top");
});
