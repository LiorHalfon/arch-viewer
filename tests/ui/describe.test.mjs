import assert from "node:assert/strict";
import { test } from "node:test";

import { describeEdge, describeNode, edgeStatus } from "../../src/archview/ui/describe.js";
import { sampleView } from "./support.mjs";

const node = (id, fields = {}) => ({ ...sampleView().nodes[2], id, name: id.split(".").pop(), ...fields });
const edge = (fields = {}) => ({ source: "shop.oven", target: "shop.toppings", count: 1, in_cycle: false, violation: false, abstract: false, type_checking: false, ...fields });

test("a box reads as its short name, then what it is with its full id", () => {
  const { nodes: [app, core], edges } = sampleView();
  assert.equal(describeNode(app, edges), "app (package app, 2 modules): imports 2 components here (5 imports); nothing here imports it.");
  assert.equal(describeNode(core, edges), "core (package core, 3 modules): imports nothing here; 1 component here imports it. Has a cycle inside. In the zone of pain.");
});

test("a module in a cycle says so, with no metric abbreviations or click hints", () => {
  const oven = node("shop.oven", { abstract: false, in_cycle: true, zone: "pain" });
  const edges = [edge(), edge({ source: "shop.toppings", target: "shop.oven" }), edge({ source: "shop.boxing", target: "shop.oven", count: 2 })];
  const text = describeNode(oven, edges);
  assert.equal(text, "oven (module shop.oven): imports 1 component here; 2 components here import it (3 imports). In a cycle at this level. In the zone of pain.");
  assert.ok(!/click|I \d|layer/.test(text));
});

test("an abstract module with no lines", () => {
  assert.equal(describeNode(node("core.api")), "api (module core.api): no lines to or from it here. Abstract.");
});

test("a third-party package says how many import it", () => {
  const ext = { id: "networkx", name: "networkx", kind: "external", zone: "external" };
  const edges = [edge({ target: "networkx", count: 4 }), edge({ source: "shop.dough", target: "networkx" })];
  assert.equal(describeNode(ext, edges), "networkx (third-party package networkx): 2 components here import it (5 imports).");
});

test("a line reads importer, imported, count and flags, then the full ids", () => {
  const names = { "shop.oven": "oven", "shop.toppings": "toppings" };
  const nameOf = (id) => names[id];
  assert.equal(describeEdge(edge(), nameOf), "oven imports toppings: 1 import (shop.oven → shop.toppings)");
  assert.equal(
    describeEdge(edge({ count: 3, violation: true, in_cycle: true }), nameOf),
    "oven imports toppings: 3 imports, breaks a rule, in a cycle (shop.oven → shop.toppings)",
  );
  assert.equal(describeEdge(edge({ type_checking: true })), "shop.oven imports shop.toppings: 1 import, for type checking only (shop.oven → shop.toppings)");
});

test("a line's status lists its flags for scripts", () => {
  assert.equal(edgeStatus(edge()), "");
  assert.equal(edgeStatus(edge({ violation: true, type_checking: true })), "violation type-checking");
});
