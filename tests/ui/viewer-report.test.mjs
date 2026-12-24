// What the side panel reports about a box and about the whole view (report.js), in the
// real page: details, cycles, rules, and the metrics as a table and a chart.
import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { CHECKOUT, openViewer, shopAnswers, until } from "./page.mjs";

const page = await openViewer();
const { state } = page;
const details = (id) => page.click(page.box(id), { shiftKey: true });
const facts = () => Object.fromEntries(page.all("#panel .facts dt").map((dt) => [page.text(dt), page.text(dt.nextElementSibling)]));
const items = (selector) => page.all(selector).map(page.text);
const node = (id) => state.view.nodes.find((n) => n.id === id);

beforeEach(async () => {
  Object.assign(page.answers, shopAnswers());
  state.views.clear();
  await page.start();
});

// ---------- a box's details ----------

test("a package's details: its facts, its metrics and what it depends on", () => {
  details("shop.orders");

  assert.equal(page.text("#panel-title h2"), "orders");
  assert.equal(page.text("#panel-title .sub"), "shop.orders");
  const { Kind, Layer, Zone, ...numbers } = facts();
  assert.deepEqual([Kind, Layer, Zone], [`package, ${node("shop.orders").module_count} modules`, String(node("shop.orders").layer), "zone of pain"]);
  assert.equal(numbers["Instability I"], "0.00 imports 0 modules, imported by 9, in the whole project");
  assert.ok(page.find("#panel .zone.zone-pain"));
  assert.deepEqual(items("#panel .actions button"), ["Open", "Focus neighbours", "What it reaches", "What reaches it"]);
  assert.ok(page.box("shop.orders").classList.contains("selected"));
  assert.equal(page.text("#panel p.hint"), "none", "it depends on nothing at this level");
});

test("a module's details offer its source, and a broken rule marks the line", async () => {
  await page.visit(`#/${CHECKOUT}`);
  details(`${CHECKOUT}.receipt`);

  assert.deepEqual(items("#panel .actions button"), ["Source", "Focus neighbours", "What it reaches", "What reaches it"]);
  assert.deepEqual(items("#panel .links li"), ["cart (1) rule", "payment (1)"]);
  page.click('[data-act="source"]');
  await until(() => page.find("#panel .source"));
  assert.equal(page.text("#panel-title h2"), "receipt");
});

test("marks in the title: abstract, in a cycle", async () => {
  await page.visit(`#/${CHECKOUT}`);
  node(`${CHECKOUT}.shipping`).abstract = true;
  details(`${CHECKOUT}.shipping`);
  assert.deepEqual(items("#panel-title .badge"), ["abstract", "cycle"]);
  assert.equal(page.text(page.find("#panel .zone-pain")), "zone of pain");
});

test("a third-party package's details have no metrics", async () => {
  page.click("#opt-externals");
  page.fire("#opt-externals", "change");
  await until(() => page.find("#graph g.node.external"));
  page.click(page.find("#graph g.node.external"));
  assert.deepEqual(Object.keys(facts()), ["Kind", "Layer", "Imports", "Imported by"]);
  assert.equal(facts().Kind, "external");
  page.click("#opt-externals");
  page.fire("#opt-externals", "change");
  await until(() => !page.find("#graph g.node.external"));
});

test("a planned box says it is not built yet, with the plan's note, and has no source", async () => {
  const view = page.answers[`view?root=${CHECKOUT}`];
  Object.assign(view.nodes.find((n) => n.name === "cart"), { planned: true, note: "holds <items>" });
  Object.assign(view.edges.find((e) => e.source.endsWith("receipt") && e.target.endsWith("cart")), { planned: true });
  Object.assign(view.edges.find((e) => e.source.endsWith("tax") && e.target.endsWith("cart")), { removing: true });
  await page.visit(`#/${CHECKOUT}`);

  page.click(page.box(`${CHECKOUT}.cart`));  // a plain click: there is no source to show
  assert.equal(page.text("#panel .plan-note"), "will be added Planned, not built yet. holds <items>");
  assert.deepEqual(items("#panel .actions button"), ["Focus neighbours", "What it reaches", "What reaches it"]);
  assert.ok(items("#panel .links li").includes("receipt (1) rule will be added"));
  assert.ok(items("#panel .links li").includes("tax (1) will be removed"));

  node(`${CHECKOUT}.cart`).note = "";
  page.click(page.box(`${CHECKOUT}.cart`));
  assert.equal(page.text("#panel .plan-note"), "will be added Planned, not built yet.");
});

test("the details' buttons open the package and focus what it touches", async () => {
  details("shop.reports");
  page.click('[data-act="neighbours"]');
  assert.equal(page.text("#notes strong"), "reports and its neighbours");
  assert.ok(page.lit().includes("reports"));
  page.click('[data-act="reaches"]');
  assert.equal(page.text("#notes strong"), "what reports reaches");
  page.click('[data-act="reached"]');
  assert.equal(page.text("#notes strong"), "what reaches reports");
  assert.ok(page.lit().includes("main"));
  page.click("#clear-focus");
  assert.equal(page.$("notes").hidden, true);

  page.click('[data-act="open"]');
  await until(() => page.window.location.hash === "#/shop.reports");
});

test("a line in the details opens its imports", () => {
  details("shop.reports");
  page.click("#panel .links li");
  assert.match(page.text("#panel-title h2"), / → /);
  assert.ok(page.all("#panel .imports li").length);
});

// ---------- metrics ----------

test("the chart explains the metrics, and its dots light their boxes", () => {
  details("shop.orders");
  page.click("#panel [data-explain]");
  const dots = page.all("#panel .dot");
  assert.ok(dots.length > 2);

  page.fire(dots[0], "mouseenter");
  assert.equal(page.lit().length, page.all("#graph g.node.related").length);
  assert.ok(page.find("#graph svg").classList.contains("focusing"));
  assert.ok(page.find("#panel svg").classList.contains("focus"));
  page.fire(dots[0], "mouseleave");
  assert.ok(!page.find("#graph svg").classList.contains("focusing"));

  page.click(dots[0]);
  const flashed = page.all("#graph g.node.flash");
  assert.ok(flashed.length >= 1);
  page.fire(flashed[0], "animationend");
  assert.ok(!flashed[0].classList.contains("flash"));
});

test("hovering a box marks its dot, and a pinned focus is left alone by the chart", () => {
  page.click("#metrics-table");
  page.click("#panel-title [data-explain]");
  page.fire(page.box("shop.orders"), "mouseenter");
  assert.equal(page.all("#panel .dot.on").length, 1);
  page.fire(page.box("shop.orders"), "mouseleave");
  assert.equal(page.all("#panel .dot.on").length, 0);

  details("shop.orders");
  page.click('[data-act="neighbours"]');
  page.click("#panel [data-explain]");
  const before = page.lit();
  page.fire("#panel .dot", "mouseenter");
  page.fire("#panel .dot", "mouseleave");
  assert.deepEqual(page.lit(), before);
});

test("the table lists the boxes, most distant first, and sorts by any column", () => {
  page.click("#metrics-table");
  const names = () => page.all("#panel tbody tr td:first-child").map(page.text);
  const head = (key) => page.find(`#panel th[data-k="${key}"]`);
  assert.equal(names()[0], "orders");
  assert.equal(page.text(head("distance")), "D ▾");

  page.click(head("distance"));
  assert.equal(page.text(head("distance")), "D ▴");
  assert.equal(names().at(-1), "orders");

  page.click(head("name"));
  const down = names();
  assert.deepEqual(down, [...down].sort().reverse());
  page.click(head("name"));
  assert.deepEqual(names(), [...down].reverse());

  page.click(page.find('#panel tr[data-id="shop.orders"]'));
  assert.equal(page.text("#panel-title h2"), "orders");
});

test("the table marks abstract boxes, and a box without a number sorts last", () => {
  node("shop.db").abstract = true;
  Object.assign(node("shop.main"), { instability: null, distance: null });
  page.click("#metrics-table");
  assert.equal(page.text(page.find('#panel tr[data-id="shop.db"] .badge')), "abs");
  assert.equal(page.text(page.all("#panel tbody tr").at(-1).querySelector("td")), "main");
  assert.match(page.text('#panel tr[data-id="shop.main"]'), /–/);
});

// ---------- cycles ----------

const loops = () => page.all("#panel .loops li");

test("the cycles panel lists each loop, and hovering one lights it", async () => {
  await page.visit(`#/${CHECKOUT}`);
  page.click("#show-cycles");
  assert.equal(page.text("#panel-title .sub"), "1 cycle, made of 1 loop");
  assert.deepEqual(items("#panel h3"), ["discounts → shipping → discounts"]);
  assert.deepEqual(loops().map(page.text), ["discounts → shipping → discounts imports along it: 1, 1"]);

  page.fire(loops()[0], "mouseenter");
  assert.deepEqual(page.lit(), ["discounts", "shipping"]);
  page.fire(loops()[0], "mouseleave");
  assert.ok(!page.find("#graph svg").classList.contains("focusing"));

  page.click(loops()[0]);
  assert.equal(page.text("#notes strong"), "discounts → shipping → discounts");
  page.fire("#panel h3", "mouseenter");
  page.fire("#panel h3", "mouseleave");
  assert.deepEqual(page.lit(), ["discounts", "shipping"], "the pinned loop is back");

  page.click("#cycles-all");
  assert.equal(page.text("#notes strong"), "every cycle");
});

test("a cycle in the notes opens the panel at it and lights its boxes", async () => {
  await page.visit(`#/${CHECKOUT}`);
  page.click("#notes li");
  assert.equal(page.text("#panel-title h2"), "Cycles at this level");
  assert.equal(page.find('#panel section[data-tangle="0"]').dataset.scrolledTo, "yes");
  assert.deepEqual(page.lit(), ["discounts", "shipping"]);
});

test("a tangle with more loops than it lists says so", async () => {
  const view = page.answers[`view?root=${CHECKOUT}`];
  const ids = view.nodes.map((n) => n.id);
  const [line] = view.edges;
  view.edges = ids.flatMap((source) => ids.filter((t) => t !== source).map((target) => ({ ...line, source, target, count: 2 })));
  view.cycles = [ids];
  await page.visit(`#/${CHECKOUT}`);
  page.click("#show-cycles");
  assert.equal(page.text("#panel-title .sub"), "1 cycle, made of 30+ loops");
  assert.equal(page.text("#panel .loop-count"), "the first 30 loops, shortest first");
  assert.equal(page.text("#panel h3"), "tangle of 6: cart, discounts, payment, receipt, shipping, tax");
});

// ---------- rules ----------

const rules = async () => {
  page.$("panel-title").innerHTML = "";
  page.click("#rules");
  await until(() => /Rules pass|failing problem/.test(page.text("#panel-title")));
};
const report = (fields) => ({ project: "shop", ok: true, components: ["a", "b"], problems: [], warnings: [], unused_allowances: [], scopes: [], ...fields });
const problem = (fields) => ({ kind: "not_allowed", rule: "archview.allowed.a", components: ["a", "b"], count: 1, fails: true, baselined: 0, reason: null, hint: "move it", imports: [], ...fields });
const imported = { importer: `${CHECKOUT}.receipt`, imported: `${CHECKOUT}.cart`, file: "receipt.py", line: 3, text: "from cart import Cart", type_checking: false, lazy: false, violation: true };

test("the rules panel lists what check says, under each rules file", async () => {
  await rules();
  assert.equal(page.text("#panel-title h2"), "2 failing problems");
  assert.equal(page.text("#panel-title .sub"), "archview.toml · 7 components");
  assert.deepEqual(items("#panel h3.group"), ["shop.orders.checkout"]);
  assert.deepEqual(items("#panel .problem .head"), ["not allowed: receipt → cart", "cycle: discounts → shipping → discounts"]);
  assert.match(page.text("#panel .problem .reason"), /^Why: receipt changes when/);
  assert.match(page.text("#panel .problem .sub"), /^archview.allowed.receipt · 1 import$/);

  page.click("#panel .imports li");
  await until(() => page.find("#panel .source"));
  assert.equal(page.text("#panel-title .sub"), "shop/orders/checkout/receipt.py:3");
});

test("a project without problems says so, with its warnings and unused allowances", async () => {
  page.answers.check = report({ warnings: [{ message: "b has no rule" }], unused_allowances: [{ from: "a", to: "b" }] });
  await rules();
  assert.equal(page.text("#panel-title h2"), "Rules pass");
  assert.equal(page.text("#panel-title .sub"), "archview.toml · 2 components");
  assert.equal(page.text("#panel-body"), "No problems.Allowed but unuseda → bWarningsb has no rule");
});

test("known problems come after the failing ones, and say why they pass", async () => {
  page.answers.check = report({ problems: [
    problem({ kind: "cycle", fails: false, count: 2 }),
    problem({ fails: false, baselined: 3, count: 4 }),
    problem({ imports: [imported] }),
  ] });
  await rules();
  assert.deepEqual(items("#panel .head"), ["not allowed: a → b", "cycle: a → b → a (reported only)", "not allowed: a → b (known)"]);
  assert.deepEqual(items("#panel .problem > .sub"), ["archview.allowed.a · 1 import", "archview.allowed.a · 2 edges", "archview.allowed.a · 4 imports · 3 in the baseline"]);
  assert.equal(page.all("#panel .problem.known").length, 2);
});

test("a rule broken through other code shows its first chain and where the others start", async () => {
  const step = { ...imported, importer: `${CHECKOUT}.shipping`, line: 5 };
  page.answers.check = report({ problems: [problem({ count: 3, chains: [[imported, step], [step, imported], [step]] }), problem({ count: 1, chains: [[imported]] })] });
  await rules();
  const [many, one] = page.all("#panel .problem");
  assert.match(page.text(many), /indirect, 3 imports lead there/);
  assert.match(page.text(many), /2 more imports lead there/);
  assert.equal(many.querySelectorAll(".imports").length, 2);
  assert.equal(one.querySelectorAll(".imports").length, 1);

  page.click(many.querySelectorAll(".imports")[1].querySelector("li"));
  await until(() => page.find("#panel .source"));
  assert.equal(page.text("#panel-title .sub"), "shop/orders/checkout/shipping.py:5");
});

test("a report without scopes or with an error is fine too", async () => {
  const plain = report();
  delete plain.scopes;
  page.answers.check = plain;
  await rules();
  assert.equal(page.text("#panel-body"), "No problems.");

  delete page.answers.check;
  page.click("#rules");
  await until(() => page.toast());
  assert.equal(page.toast(), "no answer for check");
});
