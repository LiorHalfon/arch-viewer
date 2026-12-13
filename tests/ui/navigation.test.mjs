import assert from "node:assert/strict";
import { test } from "node:test";

import { treeQueryFor, viewQueryFor } from "../../src/archview/ui/api.js";
import { hrefFor, placeFromHash, placeKey } from "../../src/archview/ui/navigation.js";

test("a root's hash reads back as the same place", () => {
  for (const [root, pkg] of [["shop", null], ["shop.kitchen", null], ["src/@types/a b.ts", "web"], ["core", "core"], ["a?b#c", "x&y"]]) {
    assert.deepEqual(placeFromHash(hrefFor(root, pkg), "shop"), { root, package: pkg, plan: null });
  }
});

test("a hash names the package only inside a workspace member", () => {
  assert.equal(hrefFor("shop.kitchen", null), "#/shop.kitchen");
  assert.equal(hrefFor("src/app", "web"), "#/src%2Fapp?package=web");
});

test("an empty hash is the project's top", () => {
  for (const hash of ["", "#", "#/"]) assert.deepEqual(placeFromHash(hash, "shop"), { root: "shop", package: null, plan: null });
});

test("a place's key holds the package and the root", () => {
  assert.equal(placeKey(null, "shop"), "|shop");
  assert.equal(placeKey("web", "src"), "web|src");
});

test("a view is asked for with each filter only when it is on", () => {
  assert.equal(viewQueryFor("shop", null, { externals: false, tests: false }), "root=shop");
  assert.equal(viewQueryFor("src/app", "web", { externals: true, tests: true }), "root=src%2Fapp&package=web&externals=true&hide_tests=true");
});

test("a tree is asked for under a root, or for all of a member", () => {
  assert.equal(treeQueryFor("shop.kitchen", null, false), "root=shop.kitchen");
  assert.equal(treeQueryFor(null, "web", true), "package=web&hide_tests=true");
  assert.equal(treeQueryFor(null, null, false), "");
});

test("a hash carries the viewer's plan, and reads it back", () => {
  const plan = { component: [{ id: "shop.billing", note: "invoices & tax" }], import: [{ from: "shop.orders", to: "shop.billing" }] };
  for (const pkg of [null, "web"]) {
    const href = hrefFor("shop.kitchen", pkg, plan);
    assert.match(href, /plan=/);
    assert.deepEqual(placeFromHash(href, "shop"), { root: "shop.kitchen", package: pkg, plan });
  }
  assert.equal(hrefFor("shop", null, { component: [], import: [] }), "#/shop");
});

test("a hash with a plan that cannot be read shows the place without one", () => {
  assert.deepEqual(placeFromHash("#/shop?plan=%7Bnot%20json", "shop"), { root: "shop", package: null, plan: null });
});

test("the view, tree and export queries carry the viewer's plan", () => {
  const plan = { component: [{ id: "shop.billing", note: "" }], import: [] };
  const view = new URLSearchParams(viewQueryFor("shop", null, { externals: false, tests: false }, plan));
  assert.deepEqual(JSON.parse(view.get("plan")), { component: [{ id: "shop.billing" }] });
  const tree = new URLSearchParams(treeQueryFor("shop", null, false, plan));
  assert.equal(tree.get("plan"), view.get("plan"));
  assert.equal(viewQueryFor("shop", null, { externals: false, tests: false }, { component: [], import: [] }), "root=shop");
});
