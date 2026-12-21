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
  assert.equal(edgeStatus(edge({ violation: true, against: true, in_cycle: true })), "violation against in-cycle");
});

test("a planned box says it will be added, with the plan's note", () => {
  const slicer = node("shop.slicer", { abstract: false, planned: true, note: "slices the pizza." });
  const edges = [edge({ source: "shop.slicer", target: "shop.oven", planned: true })];
  assert.equal(
    describeNode(slicer, edges),
    "planned: slicer (module shop.slicer) will be added: imports 1 component here; nothing here imports it. Note: slices the pizza.",
  );
});

test("a line that goes up says so, another line in a tangle keeps the short form", () => {
  const nameOf = (id) => id.split(".").pop();
  assert.equal(
    describeEdge(edge({ in_cycle: true, against: true }), nameOf),
    "oven imports toppings: 1 import, in a cycle, against the flow (shop.oven → shop.toppings)",
  );
  assert.equal(describeEdge(edge({ in_cycle: true }), nameOf), "oven imports toppings: 1 import, in a cycle (shop.oven → shop.toppings)");
});

test("a planned line will be added, keeping its problems; a removed one will be removed", () => {
  const short = (id) => id.split(".").pop();
  const added = edge({ source: "shop.boxing", target: "shop.slicer", planned: true, violation: true });
  assert.equal(describeEdge(added, short), "planned: boxing imports slicer: 1 import, breaks a rule (shop.boxing → shop.slicer) will be added");
  const gone = edge({ source: "shop.boxing", target: "shop.dough", removing: true, violation: true });
  assert.equal(describeEdge(gone, short), "boxing imports dough: 1 import (shop.boxing → shop.dough) will be removed");
});

test("a line that breaks a rule ends with why the rule matters, when the rules say (ADR 0031)", () => {
  const short = (id) => id.split(".").pop();
  const why = "Boxing gets the pizza from the oven, never from the dough.";
  const broken = edge({ source: "shop.boxing", target: "shop.dough", violation: true, rules: [{ rule: "archview.allowed.boxing", reason: why }] });
  assert.equal(describeEdge(broken, short), `boxing imports dough: 1 import, breaks a rule (shop.boxing → shop.dough). Why: ${why}`);
  const two = edge({ violation: true, rules: [{ rule: "a", reason: "one" }, { rule: "b", reason: "two." }, { rule: "c", reason: null }] });
  assert.equal(describeEdge(two, short), "oven imports toppings: 1 import, breaks a rule (shop.oven → shop.toppings). Why: one. two.");
  const silent = edge({ violation: true, rules: [{ rule: "archview.allowed.oven", reason: null }] });
  assert.equal(describeEdge(silent, short), "oven imports toppings: 1 import, breaks a rule (shop.oven → shop.toppings)");
});

test("a removed line gives no reason: it will no longer break the rule", () => {
  const gone = edge({ removing: true, violation: true, rules: [{ rule: "a", reason: "one" }] });
  assert.equal(describeEdge(gone), "shop.oven imports shop.toppings: 1 import (shop.oven → shop.toppings) will be removed");
});

test("a why of several lines reads as one sentence after Why:", () => {
  const reason = "oven changes when A.\ntoppings changes when B.\nWith this import, oven may have to change when B.";
  const e = edge({ violation: true, rules: [{ rule: "r", reason }] });
  assert.equal(
    describeEdge(e, (id) => id.split(".").pop()),
    "oven imports toppings: 1 import, breaks a rule (shop.oven → shop.toppings). Why: oven changes when A. toppings changes when B. With this import, oven may have to change when B.",
  );
});

test("a line that starts a chain to a forbidden place says where it leads (ADR 0035)", () => {
  const rules = [{ rule: "archview.forbidden", reason: "db changes when the storage changes.", from: "oven", to: "db", chain: ["shop.oven.heat", "shop.toppings.list", "shop.db.session"] }];
  assert.equal(
    describeEdge(edge({ violation: true, rules }), (id) => id.split(".").pop()),
    "oven imports toppings: 1 import, breaks a rule (shop.oven → shop.toppings). oven leads to db: heat → list → session. Why: db changes when the storage changes.",
  );
});
