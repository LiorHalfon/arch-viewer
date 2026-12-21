// Showing a place, going somewhere and reading the project again (view.js, navigation.js,
// api.js), in the real page.
import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { CHECKOUT, openViewer, shopAnswers, until } from "./page.mjs";

const page = await openViewer();
const { state } = page;
const at = (root) => until(() => page.document.title === `${root} · archview`, root);

beforeEach(async () => {
  Object.assign(page.answers, shopAnswers());
  await page.start();
});

test("the top shows the project's boxes, its name and its numbers", () => {
  assert.equal(page.all("#graph g.node").length, 7);
  assert.equal(page.text("#crumbs"), "shop");
  assert.equal(page.text("#stats"), "7 boxes · 10 dependencies · no cycles");
  assert.equal(page.$("up").disabled, true);
  assert.equal(page.$("notes").hidden, true);
});

test("a click on a package opens it, and Up goes back", async () => {
  page.click(page.box("shop.orders"));
  await at("shop.orders");
  assert.equal(page.window.location.hash, "#/shop.orders");
  assert.equal(page.text("#crumbs"), "shop/orders");

  page.click("#up");
  await at("shop");
  page.click("#up");  // the top has nothing above it
  assert.equal(page.window.location.hash, "#/shop");
});

test("the breadcrumbs lead to every package above", async () => {
  await page.visit(`#/${CHECKOUT}`);
  assert.deepEqual(page.all("#crumbs a").map((a) => [a.textContent, a.getAttribute("href")]), [["shop", "#/shop"], ["orders", "#/shop.orders"]]);
  assert.equal(page.text("#crumbs .here"), "checkout");
});

test("the brand goes to the top, and shows it again when already there", async () => {
  await page.visit("#/shop.orders");
  page.click("#home");
  await at("shop");

  page.$("graph").innerHTML = "";
  page.click("#home");
  await until(() => page.box("shop.orders"));
});

test("a place the server does not know says why, and keeps the bars as they were", async () => {
  page.window.location.hash = "#/shop.nowhere";
  await until(() => /no answer/.test(page.text("#graph")));
  assert.equal(page.text("#graph"), "no answer for view?root=shop.nowhere");
  assert.equal(page.text("#crumbs"), "shop");
});

test("an error that carries no reason is told by its status", async () => {
  page.answers["view?root=shop.broken"] = new Error("Internal <Server> Error");
  page.window.location.hash = "#/shop.broken";
  await until(() => /Internal/.test(page.text("#graph")));
  assert.equal(page.text("#graph"), "Internal <Server> Error");
});

test("a place is asked for once, and keeps its zoom until it is left for good", async () => {
  page.click("#zoom-in");
  const zoom = state.zoom;
  await page.visit("#/shop.orders");
  assert.notEqual(state.zoom, zoom);
  await page.visit("#/shop");
  assert.equal(state.zoom, zoom);
  assert.equal(page.requests.filter((r) => r.path === "/api/view?root=shop").length, 0);
});

test("a filter shows the place again, fitted", async () => {
  page.click("#zoom-in");
  page.click("#opt-externals");
  page.fire("#opt-externals", "change");
  await until(() => page.all("#graph g.node.external").length);
  assert.equal(state.zoom, Math.min(1.5, (1000 - 48) / state.natural.w, (700 - 48) / state.natural.h));

  page.click("#opt-externals");
  page.fire("#opt-externals", "change");
  await until(() => !page.all("#graph g.node.external").length);
});

test("a panel about a box closes on leaving, and the metrics stay and follow", async () => {
  page.click(page.box("shop.orders"), { shiftKey: true });
  await page.visit("#/shop.orders");
  assert.equal(page.$("panel").hidden, true);

  page.click("#metrics-table");
  page.click("#panel-title [data-explain]");
  await page.visit("#/shop");
  assert.equal(page.$("panel").hidden, false);
  assert.equal(page.text("#panel-title h2"), "What instability, abstractness and zones mean");
  assert.equal(page.text("#panel-title .sub"), "shop");
});

test("a pinned focus stays when its place is shown again, and goes on leaving", async () => {
  page.click(page.box("shop.orders"), { shiftKey: true });
  page.click('[data-act="neighbours"]');
  const { sticky } = state;
  page.click("#home");
  await until(() => page.requests.length || page.find("#graph svg.focusing"));
  assert.equal(state.sticky, sticky);
  await page.visit("#/shop.orders");
  assert.equal(state.sticky, null);
});

// ---------- reading the project again ----------

test("Reanalyze reads the project again and says what it found", async () => {
  page.answers.reanalyze = { ...page.answers.project, modules: 40, generation: 2 };
  page.click("#reanalyze");
  assert.equal(page.$("reanalyze").disabled, true);
  await until(() => !page.$("reanalyze").disabled);

  assert.deepEqual(page.requests[0], { path: "/api/reanalyze", method: "POST" });
  assert.equal(page.toast(), "Reanalyzed: 40 modules, 71 imports");
  assert.equal(state.project.generation, 2);
  assert.ok(page.requests.some((r) => r.path === "/api/view?root=shop"), "the view is asked for again");
});

test("the key r reanalyzes, and a failure says why", async () => {
  delete page.answers.reanalyze;
  page.key("r");
  await until(() => page.toast());
  assert.equal(page.toast(), "Reanalyze failed: no answer for reanalyze");
  assert.equal(page.$("reanalyze").disabled, false);
});

test("a package that is gone after Reanalyze opens the nearest one above", async () => {
  await page.visit(`#/${CHECKOUT}`);
  page.answers.reanalyze = page.answers.project;
  delete page.answers[`view?root=${CHECKOUT}`];
  page.click("#reanalyze");
  await at("shop.orders");
  assert.equal(page.window.location.hash, "#/shop.orders");
});

test("a project whose every package changed its name opens at its new top", async () => {
  await page.visit("#/shop.orders");
  page.answers.reanalyze = { ...page.answers.project, project: "store" };
  const view = { ...page.answers["view?root=shop"], root: "store", project: "store" };
  page.answers["view?root=store"] = view;
  for (const root of ["shop", "shop.orders"]) delete page.answers[`view?root=${root}`];
  page.click("#reanalyze");
  await at("store");
});
