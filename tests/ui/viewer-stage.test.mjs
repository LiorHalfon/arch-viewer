// The stage (stage.js) and the keyboard (app.js) in the real page: zoom, pan, the hand,
// the room around the drawing, and the card that lists the shortcuts.
import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { openViewer, shopAnswers, until } from "./page.mjs";

const page = await openViewer();
const { fitZoom, rememberPlace, setZoom } = await import("../../src/archview/ui/stage.js");
const { state } = page;
const stage = page.$("stage");
const drawn = () => Number.parseFloat(page.find("#graph svg").style.width) / state.natural.w;
const near = (a, b) => assert.ok(Math.abs(a - b) < 1e-3, `${a} is not ${b}`);

beforeEach(async () => {
  state.places.clear();
  await page.start();
  page.click("#zoom-fit");
});

test("the buttons zoom by a quarter, and Fit fits", () => {
  const fit = state.zoom;
  near(fit, fitZoom());
  page.click("#zoom-in");
  near(drawn(), fit * 1.25);
  page.click("#zoom-out");
  near(drawn(), fit);
  page.click("#zoom-out");
  page.click("#zoom-fit");
  near(drawn(), fit);
});

test("the keys do what the buttons do", async () => {
  const fit = state.zoom;
  page.key("+");
  near(state.zoom, fit * 1.25);
  page.key("-");
  near(state.zoom, fit);
  page.key("=", { metaKey: true });
  page.key("0", { ctrlKey: true });
  near(state.zoom, fit);

  await page.visit("#/shop.orders");
  page.key("u");
  await until(() => page.window.location.hash === "#/shop");
});

test("a text field keeps its keys, and a button keeps Space", () => {
  const { zoom } = state;
  const field = page.document.createElement("input");
  page.document.body.append(field);
  assert.equal(page.key("+", {}, field).defaultPrevented, false);
  assert.equal(state.zoom, zoom);
  field.remove();
  assert.equal(page.key(" ", {}, page.$("find")).defaultPrevented, false);
  assert.ok(!stage.classList.contains("hand"));
  assert.equal(page.key("q").defaultPrevented, false);
  assert.equal(page.fire(page.document, "keydown", { key: "q" }).defaultPrevented, false, "a target that matches nothing");
});

test("Space is the hand while it is held", () => {
  page.key(" ");
  assert.ok(stage.classList.contains("hand"));
  page.fire(page.document.body, "keyup", { key: "a" });
  assert.ok(stage.classList.contains("hand"));
  page.fire(page.document.body, "keyup", { key: " " });
  assert.ok(!stage.classList.contains("hand"));
  page.key(" ");
  page.window.dispatchEvent(new page.window.Event("blur"));
  assert.ok(!stage.classList.contains("hand"));
});

test("the wheel zooms at the pointer with Ctrl, and only scrolls without", () => {
  const { zoom } = state;
  assert.equal(page.fire(stage, "wheel", { deltaY: -100 }).defaultPrevented, false);
  assert.equal(state.zoom, zoom);

  const at = () => ({ x: (300 - state.room.left + stage.scrollLeft) / state.zoom, y: (200 - state.room.top + stage.scrollTop) / state.zoom });
  const under = at();
  assert.equal(page.fire(stage, "wheel", { deltaY: -100, ctrlKey: true, clientX: 300, clientY: 200 }).defaultPrevented, true);
  near(state.zoom, zoom * Math.exp(0.2));
  near(at().x, under.x);
  near(at().y, under.y);
});

test("a scroll that leaves no box on the stage comes back to one", () => {
  for (let i = 0; i < 6; i += 1) page.click("#zoom-in");
  const still = [stage.scrollLeft, stage.scrollTop];
  page.fire(stage, "scroll");
  assert.deepEqual([stage.scrollLeft, stage.scrollTop], still, "a place that shows a box is left alone");

  stage.scrollLeft = 0;
  stage.scrollTop = 99999;
  page.fire(stage, "scroll");
  assert.notEqual(stage.scrollTop, 99999);

  state.room = null;
  stage.scrollTop = 99999;
  page.fire(stage, "scroll");
  assert.equal(stage.scrollTop, 99999, "no drawing, nothing to keep");
});

test("the room follows the stage when a panel or the window resizes it", () => {
  const [changed] = page.observers;
  changed();
  const { left } = state.room;
  page.size("stage", 600, 700);
  changed();
  assert.notEqual(state.room.left, left);
  const { room } = state;
  changed();
  assert.equal(state.room, room, "the same size changes nothing");
  page.size("stage", 1000, 700);
});

test("without a drawing there is no zoom, no room and no place to remember", async () => {
  page.answers["view?root=shop.empty"] = { ...shopAnswers()["view?root=shop"], nodes: [], edges: [] };
  await page.visit("#/shop.empty");
  const { zoom } = state;
  setZoom(3);
  assert.equal(state.zoom, zoom);
  assert.equal(state.room, null);
  assert.equal(page.fire(stage, "wheel", { deltaY: -100, ctrlKey: true }).defaultPrevented, false);
  rememberPlace();
  assert.ok(!state.places.has("|shop.empty"));
});

test("? opens the list of shortcuts, and ? or Esc closes it before the panel", () => {
  page.click(page.box("shop.orders"), { shiftKey: true });
  page.key("?");
  assert.equal(page.$("keys-help").hidden, false);
  assert.equal(page.$("keys-button").getAttribute("aria-expanded"), "true");
  assert.match(page.text("#keys-help"), /Keyboard and mouse.*reanalyze/);
  page.key("Escape");
  assert.equal(page.$("keys-help").hidden, true);
  assert.equal(page.$("panel").hidden, false);
  page.click("#keys-button");
  page.click("#keys-button");
  assert.equal(page.$("keys-help").hidden, true);
});

test("a drag on the background pans the stage", () => {
  for (let i = 0; i < 6; i += 1) page.click("#zoom-in");
  const before = stage.scrollLeft;
  const pointer = (type, x, buttons) => page.fire(page.$("graph"), type, { button: 0, buttons, pointerId: 1, clientX: x, clientY: 100 });
  pointer("pointerdown", 200, 1);
  pointer("pointermove", 150, 1);
  assert.ok(stage.classList.contains("panning"));
  assert.equal(stage.scrollLeft, before + 50);
  pointer("pointerup", 150, 0);
  assert.ok(!stage.classList.contains("panning"));
});
