import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { test } from "node:test";

import { childId, emptyPlan, planFromParam, planParam, planSize, showsPlan, withComponent, withImport, without } from "../../src/archview/ui/plan.js";

test("an empty plan is no plan in the URL", () => {
  assert.equal(planParam(null), "");
  assert.equal(planParam(emptyPlan()), "");
  assert.equal(planFromParam(""), null);
  assert.equal(planFromParam('{"component": []}'), null);
});

test("a plan goes into the URL in the plan file's shape and comes back the same", () => {
  let plan = withComponent(null, "shop.billing", "  invoices ");
  plan = withImport(plan, "shop.orders", "shop.billing");
  assert.deepEqual(JSON.parse(planParam(plan)), {
    component: [{ id: "shop.billing", note: "invoices" }],
    import: [{ from: "shop.orders", to: "shop.billing" }],
  });
  assert.deepEqual(planFromParam(planParam(plan)), plan);
  assert.equal(planSize(plan), 2);
});

test("a link's plan keeps only well-formed entries", () => {
  const read = planFromParam(JSON.stringify({
    component: [{ id: "a.b" }, { id: "" }, { note: "no id" }, "a.c"],
    import: [{ from: "a.b", to: "a.c" }, { from: "a.b" }],
    remove: [{ from: "a.b", to: "a.d" }],
  }));
  assert.deepEqual(read, { component: [{ id: "a.b", note: "" }], import: [{ from: "a.b", to: "a.c" }] });
  for (const bad of ["[]", "null", "3", "{oops"]) assert.equal(planFromParam(bad), null);
});

test("a new box is named inside the package on screen", () => {
  assert.deepEqual(childId("shop.kitchen", " slicer ", "."), { id: "shop.kitchen.slicer" });
  assert.deepEqual(childId("web/src", "Cart.tsx", "/"), { id: "web/src/Cart.tsx" });
  assert.ok(childId("shop", "  ", ".").error);
  assert.ok(childId("shop", "a.b", ".").error);
});

test("taking a box out of the plan takes its lines with it", () => {
  let plan = withComponent(null, "s.a");
  plan = withComponent(plan, "s.b");
  plan = withImport(plan, "s.a", "s.c");
  plan = withImport(plan, "s.c", "s.b");
  const left = without(plan, "component", 0);
  assert.deepEqual(left, { component: [{ id: "s.b", note: "" }], import: [{ from: "s.c", to: "s.b" }] });
  assert.deepEqual(without(left, "import", 0).import, []);
});

test("a view shows a plan when a box, a line or one import in a line is planned", () => {
  const view = (nodes, edges) => ({ nodes, edges });
  const edge = (fields = {}, imports = []) => ({ source: "a", target: "b", imports, ...fields });
  assert.equal(showsPlan(view([{ id: "a" }], [edge()])), false);
  assert.equal(showsPlan(view([{ id: "a", planned: true }], [])), true);
  assert.equal(showsPlan(view([], [edge({ removing: true })])), true);
  assert.equal(showsPlan(view([], [edge({}, [{ planned: true }])])), true);
});

// Isolation (ADR 0025): the plan lives in the URL hash. Only the layout of moved boxes
// and the viewer's options touch localStorage, and the layout is not kept while a
// plan is on screen.
test("only the layout and the options touch localStorage, and plan modules never do", () => {
  const dir = new URL("../../src/archview/ui/", import.meta.url);
  const code = (f) => readFileSync(new URL(f, dir), "utf8").replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|\s)\/\/.*$/gm, "");
  const touching = readdirSync(dir).filter((f) => f.endsWith(".js"))
    .filter((f) => /localStorage|sessionStorage|indexedDB/.test(code(f)));
  assert.deepEqual(touching.sort(), ["diagram.js", "options.js"]);
  const diagram = readFileSync(new URL("diagram.js", dir), "utf8");
  assert.match(diagram, /state\.project\?\.plan \|\| planSize\(state\.linkPlan\) \? null : browserStorage/);
});
