// A map the hosted viewer saved, in the real page: its note stays closed when the snapshot
// asks, and with no file text kept, the panel reads a file from the address it names.
import assert from "node:assert/strict";
import { afterEach, beforeEach, test } from "node:test";

import { openWarnings } from "../../src/archview/ui/panel.js";
import { CHECKOUT, openViewer, shopAnswers, until } from "./page.mjs";

const RAW = "https://raw.example/o/r/abc/";
const receipt = `${CHECKOUT}.receipt`;
const KEY = `source?module=${receipt}`;

const snapshot = { about: "<p>Drawn from o/r.</p>", about_title: "About this map", about_open: false, raw: RAW, answers: shopAnswers() };
const page = await openViewer({ snapshot, hash: `#/${CHECKOUT}` });
const opened = { panel: page.$("panel").hidden, about: page.$("about").hidden };
const served = globalThis.fetch;
let asked;

beforeEach(() => {
  // The page holds its own copy of the snapshot: change that one.
  page.state.snapshot.answers[KEY] = { ...shopAnswers()[KEY], file: "shop/orders/checkout/a b.py", text: null };
  asked = [];
  page.$("panel-title").innerHTML = "";
});

afterEach(() => { globalThis.fetch = served; });

const github = (answer) => {
  globalThis.fetch = async (url) => { asked.push(url); return answer(); };
};
const open = async () => {
  page.click(page.box(receipt));
  await until(() => page.text("#panel-title"));
};

test("a note asked closed is not open at the start, and About still opens it", () => {
  assert.deepEqual(opened, { panel: true, about: false });
  page.click("#about");
  assert.equal(page.text("#panel-title"), "About this map");
  page.click("#panel-close");
});

test("a file's text comes from its address when the saved answer has none", async () => {
  github(() => new Response("import os\n"));
  await open();
  assert.deepEqual(asked, [`${RAW}shop/orders/checkout/a%20b.py`]);
  assert.match(page.text("#panel-body"), /import os/);
});

test("a file GitHub no longer has says so", async () => {
  github(() => new Response("", { status: 404 }));
  await open();
  assert.match(page.text("#panel-title"), /shop\/orders\/checkout\/a b\.py/);
  assert.equal(page.text("#panel-body"), "GitHub no longer has this file at this commit.");
  assert.ok(page.box(receipt).classList.contains("selected"));
});

test("a request that fails says so the same way", async () => {
  github(() => { throw new TypeError("offline"); });
  await open();
  assert.equal(page.text("#panel-body"), "GitHub no longer has this file at this commit.");
});

test("a late file does not replace what the visitor opened meanwhile", async () => {
  let release;
  globalThis.fetch = () => new Promise((resolve) => { release = () => resolve(new Response("late text")); });
  page.click(page.box(receipt));
  await until(() => release);
  openWarnings();
  release();
  await new Promise((resolve) => setTimeout(resolve, 20));
  assert.equal(page.text("#panel-title h2"), "Extraction warnings");
  assert.doesNotMatch(page.text("#panel-body"), /late text/);
});
