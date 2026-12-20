// The file drawer and quick find (files.js, the finder in widgets.js), in the real page.
import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { CHECKOUT, openViewer, shopAnswers, until } from "./page.mjs";

const page = await openViewer();
const { state } = page;
const rows = () => page.all("#tree-body .row .name").map(page.text);
const row = (id) => page.find(`#tree-body .row[data-id="${id}"]`);

beforeEach(async () => {
  Object.assign(page.answers, shopAnswers());
  state.trees.clear();
  state.expanded.clear();
  await page.start();
  await until(() => page.text("#tree-head") === "shop/" && rows().length);
});

// ---------- the drawer ----------

test("the drawer lists the place's packages and files", () => {
  assert.deepEqual(rows(), ["analytics/", "api/", "db/", "orders/", "payments/", "reports/", "main.py"]);
  assert.equal(row("shop.orders").title, "open shop.orders");
  assert.equal(row("shop.main").title, "source of shop.main");
  assert.ok(row("shop.orders").classList.contains("tangled"));
  assert.equal(page.find("#tree-body [data-up]"), null, "nothing above the top");
});

test("a twisty opens a package in place and closes it again", () => {
  const twisty = () => row("shop.orders").querySelector("[data-toggle]");
  assert.equal(twisty().getAttribute("aria-label"), "Expand orders");
  page.click(twisty());
  assert.ok(rows().includes("checkout/"));
  assert.equal(twisty().getAttribute("aria-label"), "Collapse orders");
  assert.equal(row("shop.orders").parentElement.getAttribute("aria-expanded"), "true");
  assert.match(row(CHECKOUT).getAttribute("style"), /--depth:\s*1/);
  page.click(twisty());
  assert.ok(!rows().includes("checkout/"));
});

test("a click on a row opens the package or the file, and .. goes up", async () => {
  page.click(row("shop.orders").querySelector(".name"));
  await until(() => page.text("#tree-head") === "orders/");
  page.click(row(CHECKOUT));
  await until(() => page.text("#tree-head") === "checkout/");
  page.click(row(`${CHECKOUT}.cart`));
  await until(() => page.find("#panel .source"));
  await until(() => row(`${CHECKOUT}.cart`).classList.contains("current"));

  page.click("#tree-body [data-up]");
  await until(() => page.text("#tree-head") === "orders/");
});

test("a click beside the rows does nothing", () => {
  page.click("#tree-body");
  assert.equal(page.$("panel").hidden, true);
  assert.equal(page.window.location.hash, "#/shop");
});

test("a planned file has no source, and says so", () => {
  const tree = [...state.trees.values()][0];
  tree.children.push({ id: "shop.loyalty", name: "loyalty", kind: "module", abstract: true, planned: true, children: [] });
  page.click(row("shop.orders").querySelector("[data-toggle]"));  // drawn again
  assert.equal(row("shop.loyalty").title, "shop.loyalty: planned, not built yet");
  assert.equal(row("shop.loyalty").className, "row module abstract planned");
  page.click(row("shop.loyalty"));
  assert.equal(page.toast(), "shop.loyalty is planned; it has no source yet");
});

test("an empty package and one whose files cannot be read", async () => {
  page.answers["tree?root=shop.orders"] = { id: "shop.orders", name: "orders", kind: "package", children: [], parent: null };
  await page.visit("#/shop.orders");
  await until(() => page.text("#tree-body") === "Empty.");

  delete page.answers[`tree?root=${CHECKOUT}`];
  await page.visit(`#/${CHECKOUT}`);
  await until(() => /no answer/.test(page.text("#tree-body")));
  assert.equal(page.text("#tree-head"), "");
});

test("files that arrive after the reader moved on are not shown", async () => {
  page.window.location.hash = "#/shop.orders";
  await until(() => page.requests.some((r) => r.path === "/api/tree?root=shop.orders"));
  await page.visit("#/shop");
  await until(() => page.text("#tree-head") === "shop/");
  assert.ok(row("shop.main"));
});

test("the button and the key t hide and show the drawer, and the browser remembers", async () => {
  const saved = () => JSON.parse(page.window.localStorage.getItem("archview.options")).tree;
  page.click("#tree-toggle");
  assert.equal(page.$("tree").hidden, true);
  assert.equal(page.$("tree-toggle").getAttribute("aria-expanded"), "false");
  assert.equal(saved(), false);
  await page.visit("#/shop.orders");
  assert.equal(page.text("#tree-head"), "shop/", "a hidden drawer is not drawn");

  page.key("t");
  assert.equal(page.$("tree").hidden, false);
  assert.equal(saved(), true);
  await until(() => page.text("#tree-head") === "orders/");
});

// ---------- quick find ----------

const input = () => page.find("#finder input");
const found = () => page.all("#finder li").map(page.text);
const type = (text) => { input().value = text; page.fire(input(), "input"); };
const selected = () => page.all("#finder li").findIndex((li) => li.getAttribute("aria-selected") === "true");
const open = async () => {
  page.key("/");
  await until(() => !page.$("finder").hidden && found().length);
};

test("typing a part of a name finds it, best match first", async () => {
  await open();
  assert.deepEqual(found(), ["Type part of a name."]);
  type("ship");
  assert.match(found()[0], /^shipping shop.orders.checkout module$/);
  assert.equal(page.find("#finder .n").innerHTML, "<b>ship</b>ping");
  type("orders");
  assert.match(found()[0], /^orders shop package, \d+ items$/);
  type("orders.checkout.ca");
  assert.equal(page.find("#finder .n").innerHTML, "cart", "matched by its id: nothing in the name to mark");
  type("nothing like it");
  assert.deepEqual(found(), ["No package or module matches."]);
  page.key("Enter", {}, input());  // nothing to pick
  assert.equal(page.$("finder").hidden, false);
  page.key("Escape", {}, input());
  assert.equal(page.$("finder").hidden, true);
});

test("the arrows move the choice and stop at the ends, and other keys stay the field's", async () => {
  await open();
  type("s");
  const last = found().length - 1;
  page.key("ArrowUp", {}, input());
  assert.equal(selected(), 0);
  page.key("ArrowDown", {}, input());
  assert.equal(selected(), 1);
  for (let i = 0; i < 20; i += 1) page.key("ArrowDown", {}, input());
  assert.equal(selected(), last);
  assert.equal(page.key("x", {}, input()).defaultPrevented, false);
  page.key("Escape", {}, input());
});

test("a match at this level flashes; one elsewhere opens its level and flashes there", async () => {
  await open();
  type("reports");
  page.key("Enter", {}, input());
  assert.equal(page.$("finder").hidden, true);
  assert.ok(page.box("shop.reports").classList.contains("flash"));

  await open();
  type("cart");
  page.click("#finder li");
  await until(() => page.box(`${CHECKOUT}.cart`)?.classList.contains("flash"));
  assert.equal(page.window.location.hash, `#/${CHECKOUT}`);
  assert.equal(page.box(`${CHECKOUT}.cart`).dataset.scrolledTo, "yes");
  assert.equal(state.pendingFlash, null);
});

test("the project itself opens the top, and does nothing when there", async () => {
  await open();
  type("shop");
  page.key("Enter", {}, input());
  assert.equal(page.window.location.hash, "#/shop");

  await page.visit("#/shop.orders");
  await open();
  type("shop");
  page.key("Enter", {}, input());
  await until(() => page.window.location.hash === "#/shop");
});

test("a click outside closes the finder, one inside or on Find does not", async () => {
  page.click("#find");
  await until(() => found().length);
  page.fire("#finder ul", "pointerdown");
  page.fire("#find", "pointerdown");
  page.click("#finder ul");
  assert.equal(page.$("finder").hidden, false);
  page.fire("#graph", "pointerdown");
  assert.equal(page.$("finder").hidden, true);
  page.fire("#graph", "pointerdown");
});

test("the finder says when it cannot read the tree, and tries again next time", async () => {
  delete page.answers["tree?root=shop"];
  state.trees.clear();
  page.key("/");
  await until(() => found()[0] === "Could not read the package tree.");
  page.key("Escape", {}, input());

  Object.assign(page.answers, shopAnswers());
  page.click("#find");
  await until(() => found()[0] !== "Could not read the package tree.");
  page.key("Escape", {}, input());
});
