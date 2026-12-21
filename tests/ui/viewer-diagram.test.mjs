// The diagram (diagram.js, the hover cards in widgets.js) in the real page: hovering,
// clicking, focusing, and dragging a box.
import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { CHECKOUT, openViewer, shopAnswers } from "./page.mjs";
import { STORE_KEY } from "../../src/archview/ui/drag.js";

const page = await openViewer();
const { redraw } = await import("../../src/archview/ui/diagram.js");  // reads the page as it loads
const { state } = page;
const svg = () => page.find("#graph svg");
const card = () => page.find(".hovercard");
const node = (id) => state.view.nodes.find((n) => n.id === id);
const [receipt, cart, payment, shipping] = ["receipt", "cart", "payment", "shipping"].map((name) => `${CHECKOUT}.${name}`);
const kept = () => JSON.parse(page.window.localStorage.getItem(STORE_KEY) ?? "{}");

beforeEach(async () => {
  Object.assign(page.answers, shopAnswers());
  state.views.clear();
  page.window.localStorage.removeItem(STORE_KEY);
  await page.start(`#/${CHECKOUT}`);
});

// ---------- hovering ----------

test("hovering a box lights it and its neighbours, and shows its card", () => {
  page.fire(page.box(receipt), "mouseenter");
  assert.deepEqual(page.lit(), ["cart", "payment", "receipt"]);
  assert.ok(page.line(receipt, cart).classList.contains("out"));
  assert.equal(card().hidden, false);
  assert.equal(page.text(".hovercard .t"), "receipt");
  assert.match(page.text(card()), /module · layer 0/);
  assert.match(page.text(card()), /imports2 boxes · 2 imports/);
  assert.equal(page.text(".hovercard .tip"), "click for source · drag to move · shift-click for details");

  page.fire(page.box(receipt), "mouseleave");
  assert.ok(!svg().classList.contains("focusing"));
  assert.equal(card().hidden, true);
});

test("a card tells a package, an abstract box, and a number there is none of", async () => {
  await page.visit("#/shop.orders");
  Object.assign(node(CHECKOUT), { abstract: true, instability: null });
  page.fire(page.box(CHECKOUT), "mouseenter");
  assert.equal(page.text(".hovercard .t"), "checkout abstract");
  assert.match(page.text(card()), /package, 7 modules · layer/);
  assert.match(page.text(".hovercard .bars"), /^instability–abstractness/);
  assert.match(page.text(".hovercard .tip"), /^click to open/);
});

test("a third-party package's card has no numbers of its own", () => {
  Object.assign(node(cart), { kind: "external" });
  page.fire(page.box(cart), "mouseenter");
  assert.match(page.text(card()), /^cartthird-party package.*click for details$/);
  assert.equal(page.find(".hovercard .bars"), null);
});

test("a card keeps inside the diagram: on the box's left when there is no room on its right", () => {
  const host = page.$("stage").parentElement;
  host.getBoundingClientRect = () => ({ left: 100, top: 50, width: 600, height: 400 });
  const show = (left, right, top) => {
    page.box(cart).getBoundingClientRect = () => ({ left, right, top });
    page.fire(page.box(cart), "mouseenter");
    Object.defineProperties(card(), { offsetWidth: { value: 200, configurable: true }, offsetHeight: { value: 120, configurable: true } });
    page.fire(page.box(cart), "mouseenter");
    return [card().style.left, card().style.top];
  };
  assert.deepEqual(show(150, 250, 150), ["160px", "100px"]);
  assert.deepEqual(show(550, 650, 600), ["240px", "272px"]);
  // No room on either side: the side less short, the right (208 px against 218), kept inside.
  assert.deepEqual(show(100, 690, 20), ["392px", "8px"]);
  delete host.getBoundingClientRect;
});

test("hovering a line shows its card beside the pointer", () => {
  page.fire(page.line(receipt, cart), "mouseenter", { clientX: 40, clientY: 30 });
  assert.equal(page.text(".hovercard .t"), "receipt → cart");
  assert.match(page.text(card()), /1 import · breaks a rule/);
  page.fire(page.line(receipt, cart), "mouseleave");
  assert.equal(card().hidden, true);
});

test("a line's card names a box the view does not have by its short name", () => {
  const edge = state.view.edges.find((e) => e.source === receipt && e.target === cart);
  edge.rules = [{ rule: "r", reason: null, from: "a", to: "b", chain: [receipt, "shop.db.session"] }];
  page.fire(page.line(receipt, cart), "mouseenter", { clientX: 0, clientY: 0 });
  assert.equal(page.text(".hovercard .chain"), "a leads to b: receipt → session");
});

test("nothing lights up while a box is being dragged", () => {
  page.fire(page.box(receipt), "mouseleave");
  svg().classList.add("dragging");
  page.fire(page.box(receipt), "mouseenter");
  page.fire(page.line(receipt, cart), "mouseenter");
  assert.equal(card().hidden, true);
  assert.ok(!svg().classList.contains("focusing"));
});

// ---------- clicking ----------

test("a right click shows a box's details instead of the browser's menu", () => {
  const event = page.fire(page.box(cart), "contextmenu");
  assert.equal(event.defaultPrevented, true);
  assert.equal(page.text("#panel-title h2"), "cart");
});

test("a click on the background lets go of a pinned focus; one on a box does not", () => {
  page.click(page.box(cart), { shiftKey: true });
  page.click('[data-act="neighbours"]');
  assert.ok(page.box(cart).classList.contains("focus-root"));
  page.fire(page.box(receipt), "mouseenter");
  page.fire(page.box(receipt), "mouseleave");
  assert.ok(svg().classList.contains("focusing"), "a hover leaves a pinned focus alone");

  page.click(page.box(cart), { shiftKey: true });
  assert.ok(state.sticky);
  page.click("#graph");
  assert.equal(state.sticky, null);
  page.click("#graph");
  assert.ok(!svg().classList.contains("focusing"));
});

test("Esc lets go of a pinned focus too", () => {
  page.click(page.box(cart), { shiftKey: true });
  page.click('[data-act="neighbours"]');
  page.key("Escape");
  assert.equal(state.sticky, null);
  assert.equal(page.$("panel").hidden, true);
});

// ---------- dragging ----------

const press = (id, at = { x: 10, y: 10 }) => page.fire(page.box(id), "pointerdown", { button: 0, buttons: 1, pointerId: 1, clientX: at.x, clientY: at.y });
const move = (x, y, buttons = 1) => page.fire(svg(), "pointermove", { buttons, pointerId: 1, clientX: x, clientY: y });
// The browser's click after a drop is swallowed, so a test's next click waits for the next turn.
const release = async (x, y) => {
  page.fire(svg(), "pointerup", { pointerId: 1, clientX: x, clientY: y });
  await new Promise((resolve) => setTimeout(resolve));
};
const place = (id) => ({ x: Number(page.box(id).querySelector(".name").getAttribute("x")), y: Number(page.box(id).querySelector("rect.shape").getAttribute("y")) });

test("a dragged box takes its lines along, and stays where it is dropped", async () => {
  const before = place(cart), other = page.line(shipping, payment)?.querySelector(".line").getAttribute("d");
  press(cart);
  move(60, 40);
  assert.equal(page.box(cart).getAttribute("transform"), "translate(50 30)");
  assert.ok(svg().classList.contains("dragging"));
  const line = page.line(receipt, cart);
  assert.ok(line.classList.contains("preview"));
  assert.equal(line.querySelector(".line").getAttribute("d"), line.querySelector(".hit").getAttribute("d"));
  if (other) assert.equal(page.line(shipping, payment).querySelector(".line").getAttribute("d"), other);

  await release(60, 40);
  assert.deepEqual(place(cart), { x: before.x + 50, y: before.y + 30 });
  assert.equal(page.$("reset-layout").disabled, false);
  assert.deepEqual(Object.keys(Object.values(kept())[0]), [cart]);
});

test("a moved box is there again after leaving, until Reset layout", async () => {
  const before = place(cart);
  press(cart);
  move(60, 40);
  await release(60, 40);
  const moved = place(cart);
  await page.visit("#/shop.orders");
  assert.equal(page.$("reset-layout").disabled, true);
  await page.visit(`#/${CHECKOUT}`);
  assert.deepEqual(place(cart), moved);

  page.click("#reset-layout");
  assert.deepEqual(place(cart), before);
  assert.deepEqual(kept(), {});
});

test("a drop past the edge grows the drawing, and the rest stays where it was", async () => {
  const { x, w } = state.box;
  press(cart);
  move(-900, 10);
  await release(-900, 10);
  assert.ok(state.box.x < x && state.box.w > w);
  page.click("#reset-layout");
  assert.equal(state.box.w, w);
});

test("a press that does not move is a click, and a cancelled drag puts the box back", async () => {
  const before = place(cart);
  press(cart);
  move(12, 11);
  await release(12, 11);
  assert.ok(!svg().classList.contains("dragging"));

  press(cart);
  move(60, 40);
  page.fire(svg(), "pointercancel", { pointerId: 1 });
  assert.deepEqual(place(cart), before);
  assert.equal(page.box(cart).getAttribute("transform"), null);
  page.fire(svg(), "pointercancel", { pointerId: 1 });
});

test("a layout moved while a plan is on screen is not kept in the browser", async () => {
  state.project.plan = { plan: "p.toml", components: [], imports: [], removes: [] };
  press(cart);
  move(60, 40);
  await release(60, 40);
  assert.deepEqual(kept(), {});
  assert.equal(page.$("reset-layout").disabled, false);
  page.click("#reset-layout");
  state.project.plan = null;
});

test("drawing again keeps a pinned focus, and without a view does nothing", () => {
  page.click(page.box(cart), { shiftKey: true });
  page.click('[data-act="neighbours"]');
  const lit = page.lit();
  redraw();
  assert.deepEqual(page.lit(), lit);

  const { view } = state, drawn = svg();
  state.view = null;
  redraw();
  assert.equal(svg(), drawn);
  state.view = view;
});
