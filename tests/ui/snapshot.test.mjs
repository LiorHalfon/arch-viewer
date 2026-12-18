import assert from "node:assert/strict";
import { test } from "node:test";

import { answerFrom, bakedPlace, snapshotKey } from "../../src/archview/ui/snapshot.js";

test("a key is the endpoint and its parameters sorted by name, unencoded", () => {
  assert.equal(snapshotKey("/api/view?root=shop&hide_tests=true"), "view?hide_tests=true&root=shop");
  assert.equal(snapshotKey("/api/source?module=src%2Fa%2Fb.ts"), "source?module=src/a/b.ts");
  assert.equal(snapshotKey("/api/project"), "project");
});

test("an answer comes from the snapshot, and a missing one says so", () => {
  const answers = { "tree?root=a": { id: "a" }, "export?format=dot&root=a": "digraph" };
  assert.deepEqual(answerFrom(answers, "/api/tree?root=a"), { id: "a" });
  assert.equal(answerFrom(answers, "/api/export?root=a&format=dot"), "digraph");
  assert.throws(() => answerFrom(answers, "/api/tree?root=b"), /tree\?root=b is not part of this demo/);
});

test("a link to a view the demo doesn't have opens its top", () => {
  const answers = { "view?root=shop": {}, "view?root=shop.orders.checkout": {} };
  const known = { root: "shop.orders.checkout", package: null, plan: null };
  assert.deepEqual(bakedPlace(known, answers, "shop"), known);
  for (const pkg of [null, "web"]) {
    const old = { root: "pizzeria.kitchen.stations", package: pkg, plan: null };
    assert.deepEqual(bakedPlace(old, answers, "shop"), { root: "shop", package: null, plan: null });
  }
  const member = { root: "shop.orders.checkout", package: "web", plan: null };
  assert.deepEqual(bakedPlace(member, answers, "shop"), { root: "shop", package: null, plan: null });
});
