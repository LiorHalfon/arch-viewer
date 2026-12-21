// The viewer as a static site (ADR 0022): snapshot.json answers instead of a server.
import assert from "node:assert/strict";
import { test } from "node:test";

import { openViewer, shopAnswers } from "./page.mjs";

const plan = encodeURIComponent(JSON.stringify({ component: [{ id: "shop.loyalty" }] }));
const page = await openViewer({ snapshot: { about: "<p>A <b>demo</b> shop.</p>", answers: shopAnswers() }, hash: `#/shop.gone?plan=${plan}` });

test("a link to a place the demo does not have opens its top, without the plan", () => {
  assert.equal(page.document.title, "shop · archview");
  assert.equal(page.state.linkPlan, null);
  assert.deepEqual(page.requests.map((r) => r.path), ["snapshot.json"]);
});

test("the demo's note is open, stays on the way down, and About opens it again", async () => {
  assert.equal(page.text("#panel-title"), "About this demo");
  assert.equal(page.find("#panel-body.about b").textContent, "demo");
  await page.visit("#/shop.orders");
  assert.equal(page.text("#panel-title"), "About this demo");
  page.click("#panel-close");
  page.click("#about");
  assert.equal(page.$("panel").hidden, false);
  page.click(page.box("shop.orders.checkout"), { shiftKey: true });
  await page.visit("#/shop");
  assert.equal(page.$("panel").hidden, true, "a box's details are not the note");
});

test("nothing reads the source again, and no plan can be made", () => {
  assert.equal(page.$("reanalyze").hidden, true);
  assert.equal(page.$("plan-menu").hidden, true);
  assert.equal(page.$("plan").hidden, true);
  page.key("r");
  assert.equal(page.$("reanalyze").disabled, false);
  page.key("?");
  assert.doesNotMatch(page.text("#keys-help"), /reanalyze/);
});
