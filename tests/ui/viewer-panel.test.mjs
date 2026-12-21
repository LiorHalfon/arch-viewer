// The side panel (panel.js) in the real page: a line's imports, a file's source, the
// extraction warnings, and the handle that resizes it.
import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { edgeKey } from "../../src/archview/ui/layout.js";
import { CHECKOUT, openViewer, shopAnswers, until } from "./page.mjs";

const coloured = [];
const page = await openViewer({
  hljs: {
    getLanguage: (name) => name === "python",
    highlight: (text, { language }) => { coloured.push(language); return { value: `<i>${text.length}</i>` }; },
  },
});
const { state } = page;
const items = (selector) => page.all(selector).map(page.text);
const [receipt, cart, shipping] = ["receipt", "cart", "shipping"].map((name) => `${CHECKOUT}.${name}`);
const source = async (id) => {
  page.$("panel-title").innerHTML = "";
  page.click(page.box(id));
  await until(() => page.text("#panel-title"));
};

beforeEach(async () => {
  Object.assign(page.answers, shopAnswers());
  state.views.clear();
  await page.start(`#/${CHECKOUT}`);
});

test("a click on a line lists its imports and the rule it breaks", async () => {
  page.click(page.line(receipt, cart));
  assert.equal(page.text("#panel-title h2"), "receipt → cart breaks a rule");
  assert.equal(page.text("#panel-title .sub"), "1 import");
  assert.match(page.text("#panel .line-rule"), /^\[archview.allowed.receipt\]Why: receipt changes when/);
  assert.equal(page.text("#panel .imports .text"), "from shop.orders.checkout.cart import Cart");
  assert.ok(page.line(receipt, cart).classList.contains("selected"));

  page.click("#panel .imports li");
  await until(() => page.find("#panel .source"));
  assert.equal(page.text("#panel-title .sub"), "shop/orders/checkout/receipt.py:3");
  assert.ok(!page.line(receipt, cart).classList.contains("selected"));
});

test("a line's marks, its chain, and what a plan takes out", async () => {
  const edge = state.view.edges.find((e) => e.source === receipt && e.target === cart);
  Object.assign(edge, { in_cycle: true, abstract: true, count: 2, rules: [{ rule: "r", from: "a", to: "b", chain: [receipt, cart], reason: null }] });
  page.click(page.line(receipt, cart));
  assert.deepEqual(items("#panel-title .badge"), ["breaks a rule", "cycle", "abstraction"]);
  assert.equal(page.text("#panel .line-rule"), "[r]a leads to b: receipt → cart");

  edge.removing = true;
  page.click(page.line(receipt, cart));
  assert.equal(page.find("#panel .line-rule"), null);
  Object.assign(edge, { removing: false, violation: false, in_cycle: false, abstract: false, rules: undefined });
  page.click(page.line(receipt, cart));
  assert.equal(page.text("#panel-title h2"), "receipt → cart");
});

test("a file's source marks the lines that import, and they lead there", async () => {
  await source(receipt);
  assert.equal(page.text("#panel-title h2"), "receipt");
  assert.equal(page.text("#panel-title .sub"), "shop/orders/checkout/receipt.py");
  assert.equal(coloured.at(-1), "python");
  assert.ok(page.$("panel-body").classList.contains("code"));
  const imports = page.all("#panel .gutter .imp");
  assert.deepEqual(imports.map((s) => s.dataset.line), ["3", "4"]);
  assert.equal(imports[0].title, `imports ${cart} (breaks a rule) (click to open)`);
  assert.equal(imports[1].title, `imports ${CHECKOUT}.payment (click to open)`);
  assert.equal(page.all("#panel .mark").length, 2);
  assert.equal(page.text('#tree-body .row.current .name'), "receipt.py");

  page.click(imports[0]);
  await until(() => /cart/.test(page.text("#panel-title")));
  assert.equal(page.text("#panel-title h2"), "cart");
});

test("source lines say a broken rule and what the analysis could not follow", async () => {
  const answer = page.answers[`source?module=${receipt}`];
  answer.abstract = true;
  answer.file = "receipt.unknown.ts";
  answer.text = "one\ntwo\nthree";
  answer.imports = [{ line: 1, imported: cart, violation: true }, { line: 1, imported: shipping, violation: false }];
  answer.warnings = [{ line: 2, kind: "dynamic_import" }, { line: 2, kind: "unresolved_import" }, { line: 3, kind: "unreadable_file", target: "no <parser>" }];
  await source(receipt);

  assert.equal(page.text("#panel-title h2"), "receipt abstract");
  const [one, two, three] = page.all("#panel .gutter span");
  assert.equal(one.title, `imports ${cart} (breaks a rule)\nimports ${shipping} (click to open)`);
  assert.equal(two.title, "dynamic import: not followed · unresolved import: not resolved");
  assert.equal(page.text(two), "2⚠");
  assert.equal(three.title, "unreadable file: no <parser>");
  assert.equal(page.all("#panel .mark.target").length, 1);
  assert.equal(coloured.at(-1), "plaintext", "a grammar highlight.js does not have");
  assert.ok(page.find("#panel code.language-plaintext"));
});

test("a source opened at a line scrolls to it and marks it", async () => {
  page.size("panel-body", 400, 300);
  page.click(page.line(receipt, cart));
  state.view.edges.find((e) => e.source === receipt && e.target === cart).imports[0].line = 20;
  page.click("#panel .imports li");
  await until(() => page.find("#panel .source"));
  assert.equal(page.$("panel-body").scrollTop, 19 * 18 - 100);
  assert.match(page.all("#panel .mark.target").at(-1).getAttribute("style"), /19/);
});

test("a file the server cannot give says why, and the panel stays as it was", async () => {
  page.click(page.box(`${CHECKOUT}.tax`));
  await until(() => page.toast());
  assert.equal(page.toast(), `no answer for source?module=${CHECKOUT}.tax`);
  assert.equal(page.$("panel").hidden, true);
});

test("closing the panel clears what it marked, in the diagram and in the files", async () => {
  await source(receipt);
  assert.ok(page.box(receipt).classList.contains("selected"));
  page.click("#panel-close");
  assert.equal(page.$("panel").hidden, true);
  assert.equal(state.source, null);
  assert.equal(page.all(".selected").length, 0);
  await until(() => !page.find("#tree-body .current"));

  await source(receipt);
  page.click(page.box(receipt), { altKey: true });  // another panel instead of the source
  assert.equal(state.source, null);
});

test("the warnings open from the stats, and each opens its file", async () => {
  state.project.warnings = [
    { kind: "unresolved_import", module: receipt, file: "receipt.py", line: 4, text: "import x", target: "x" },
    { kind: "something_new", module: cart, file: "cart.py", line: 1, text: "?", target: null },
    { kind: "dynamic_import", module: cart, file: "cart.py", line: 2, text: "import_module(n)", target: "n" },
  ];
  await page.visit(`#/${CHECKOUT}`);
  assert.equal(page.text("#show-warnings"), "⚠ 1 dynamic import · 1 something new · 1 unresolved import");
  page.click("#show-warnings");
  assert.deepEqual(items("#panel .target"), ["could not resolve x", "target not a literal", "target n"]);
  assert.deepEqual(items("#panel .badge"), ["unresolved import", "something_new", "dynamic import"]);
  page.click("#panel .imports li");
  await until(() => page.find("#panel .source"));
  assert.equal(page.text("#panel-title .sub"), "shop/orders/checkout/receipt.py:4");
  state.project.warnings = [];
});

// What is marked on the diagram now: a box by its name, a line by its ends.
const marked = () => page.all("#graph .selected").map((g) => (g.dataset.id ?? `${g.dataset.source}>${g.dataset.target}`).replaceAll(`${CHECKOUT}.`, ""));

test("the panel of a line, a box or a file leaves its mark on the diagram, and only that one", async () => {
  page.click(page.line(receipt, cart));
  assert.deepEqual(marked(), ["receipt>cart"]);
  assert.equal(state.openLine, edgeKey(receipt, cart));

  page.click(page.box(shipping), { shiftKey: true });
  assert.deepEqual(marked(), ["shipping"]);
  assert.equal(state.openLine, null);

  page.click(page.line(receipt, cart));
  await source(cart);
  assert.deepEqual(marked(), ["cart"]);
  assert.equal(state.openLine, null);
});

test("another panel, or none, leaves no line open and nothing marked", () => {
  for (const next of ["#show-cycles", "#panel-close"]) {
    page.click(page.line(receipt, cart));
    assert.ok(marked().length && state.openLine, next);
    page.click(next);
    assert.deepEqual([marked(), state.openLine], [[], null], next);
  }
});

test("the handle resizes the panel, keeps the width, and a double click puts it back", () => {
  page.click(page.box(receipt), { shiftKey: true });
  const width = () => page.$("main").style.getPropertyValue("--panel-w");
  page.$("panel").getBoundingClientRect = () => ({ width: 400 });
  page.fire("#panel-resize", "keydown", { key: "ArrowLeft" });
  assert.equal(width(), "416px");
  assert.equal(JSON.parse(page.window.localStorage.getItem("archview.options")).panel, 416);
  page.fire("#panel-resize", "dblclick");
  assert.equal(width(), "360px");
  assert.equal(JSON.parse(page.window.localStorage.getItem("archview.options")).panel, 360);
});
