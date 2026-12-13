import assert from "node:assert/strict";
import { test } from "node:test";

import { treeQueryFor, viewQueryFor } from "../../src/archview/ui/api.js";
import { hrefFor, placeFromHash, placeKey } from "../../src/archview/ui/navigation.js";

test("a root's hash reads back as the same place", () => {
  for (const [root, pkg] of [["shop", null], ["shop.kitchen", null], ["src/@types/a b.ts", "web"], ["core", "core"], ["a?b#c", "x&y"]]) {
    assert.deepEqual(placeFromHash(hrefFor(root, pkg), "shop"), { root, package: pkg });
  }
});

test("a hash names the package only inside a workspace member", () => {
  assert.equal(hrefFor("shop.kitchen", null), "#/shop.kitchen");
  assert.equal(hrefFor("src/app", "web"), "#/src%2Fapp?package=web");
});

test("an empty hash is the project's top", () => {
  for (const hash of ["", "#", "#/"]) assert.deepEqual(placeFromHash(hash, "shop"), { root: "shop", package: null });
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
