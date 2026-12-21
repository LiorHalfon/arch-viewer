// The header's count of hidden lines, the View menu's checkbox and, at a phone's width,
// the strip under the map: one option, three controls, on a page that is only as real as
// they need.
import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { state } from "../../src/archview/ui/state.js";
import { bindButtons, bindMenus, notes, stats } from "../../src/archview/ui/toolbar.js";
import { edge } from "./support.mjs";

let page, saved, media;

const element = () => ({
  style: { setProperty() {} }, classList: { add() {}, remove() {}, toggle() {} }, setAttribute() {},
  querySelector: () => null, querySelectorAll: () => [],
});

// `total` lines, the first two of them implied.
const viewOf = (total) => ({
  nodes: [], cycles: [], project: "shop", separator: ".",
  edges: Array.from({ length: total }, (_, i) => edge(`a${i}`, `b${i}`, 1, { main: i > 1 })),
});
const show = (view) => { state.view = view; stats(view); notes(); };
const strip = () => (page.notes.hidden ? null : page.notes.innerHTML);
const HIDDEN = "A longer chain of imports already connects these boxes. Point at a box to see all of its lines.";
const ALL = "Hide the lines that a longer chain of imports already makes.";
const pick = (checked) => { page["opt-lines"].checked = checked; page["opt-lines"].onchange(); };

beforeEach(() => {
  page = {};
  saved = {};
  globalThis.document = { getElementById: (id) => (page[id] ??= element()), querySelectorAll: () => [] };
  Object.defineProperty(globalThis, "localStorage", { configurable: true, writable: true, value: { setItem: (key, value) => { saved[key] = JSON.parse(value); } } });
  media = { matches: false, listeners: [], addEventListener: (_, f) => media.listeners.push(f) };
  media.change = (matches) => { media.matches = matches; media.listeners.forEach((f) => f({ matches })); };
  globalThis.matchMedia = () => media;
  page.fold = { parentElement: { insertBefore() {} }, nextElementSibling: null };
  page.more = { lastElementChild: { append() {} }, addEventListener() {} };
  state.view = null;
  state.sticky = null;
  state.project = { project: "shop", separator: ".", warnings: [] };
  state.options.everyLine = false;
  state.held = {};
  bindMenus({ onFilter: () => assert.fail("hiding lines does not fit the view again") });
  bindButtons({ onReanalyze() {} });
});

test("the header says how many lines are hidden, beside how many there are", () => {
  show(viewOf(40));
  assert.match(page.stats.innerHTML, /^0 boxes · 40 dependencies, <button class="link plain" id="show-lines" title="A longer chain of imports already connects these boxes\. Point at a box to see all of its lines\.">2 hidden<\/button> · no cycles$/);
  assert.equal(page["opt-lines-row"].hidden, false);
});

test("a small view has neither the button nor the checkbox, also with every line asked for", () => {
  for (const every of [false, true]) {
    state.options.everyLine = every;
    show(viewOf(30));
    assert.equal(page.stats.innerHTML, "0 boxes · 30 dependencies · no cycles");
    assert.equal(page["opt-lines-row"].hidden, true);
  }
});

test("the button and the checkbox change one option, stay in step, and it is kept", () => {
  state.held = { legend: true };
  state.options.legend = false;
  show(viewOf(40));

  page["show-lines"].onclick();
  assert.deepEqual([state.options.everyLine, page["opt-lines"].checked, page["show-lines"].textContent], [true, true, "showing all"]);
  assert.equal(saved["archview.options"].everyLine, true);
  assert.equal(saved["archview.options"].legend, true, "what a narrow start overrode is kept");

  page["show-lines"].onclick();
  assert.deepEqual([state.options.everyLine, page["opt-lines"].checked, page["show-lines"].textContent], [false, false, "2 hidden"]);

  pick(true);
  assert.deepEqual([state.options.everyLine, page["show-lines"].textContent], [true, "showing all"]);
  pick(false);
  assert.deepEqual([state.options.everyLine, page["show-lines"].textContent], [false, "2 hidden"]);
  assert.equal(saved["archview.options"].everyLine, false);
});

test("the header's button says what a click on it would do, in each state", () => {
  show(viewOf(40));
  assert.ok(page.stats.innerHTML.includes(`title="${HIDDEN}">2 hidden<`));
  page["show-lines"].onclick();
  assert.equal(page["show-lines"].title, ALL);
  page["show-lines"].onclick();
  assert.equal(page["show-lines"].title, HIDDEN);
  state.options.everyLine = true;
  show(viewOf(40));
  assert.ok(page.stats.innerHTML.includes(`title="${ALL}">showing all<`), "also when the header is drawn in that state");
});

test("on a phone's width the strip under the map says how many lines are hidden", () => {
  media.change(true);
  show(viewOf(40));
  assert.match(strip(), /^<section class="lines-bar"><span id="strip-lines">2 of 40 dependencies hidden<\/span> <button id="strip-switch">Show all<\/button><\/section>$/);
  state.options.everyLine = true;
  show(viewOf(40));
  assert.match(strip(), />Showing all 40 dependencies<.*>Hide 2</);
  show(viewOf(30));
  assert.equal(strip(), null, "a small view hides nothing, so there is no strip");
});

test("the strip's button, the header's and the checkbox stay in step", () => {
  media.change(true);
  show(viewOf(40));
  const said = () => [page["strip-lines"].textContent, page["strip-switch"].textContent, page["show-lines"].textContent, page["opt-lines"].checked, state.options.everyLine];
  const [all, hidden] = [["Showing all 40 dependencies", "Hide 2", "showing all", true, true], ["2 of 40 dependencies hidden", "Show all", "2 hidden", false, false]];
  page["strip-switch"].onclick();
  assert.deepEqual(said(), all);
  assert.equal(saved["archview.options"].everyLine, true);
  page["strip-switch"].onclick();
  assert.deepEqual(said(), hidden);
  page["show-lines"].onclick();
  assert.deepEqual(said(), all);
  pick(false);
  assert.deepEqual(said(), hidden);
});

test("a wide window has no strip for the lines, and crossing the width needs no reload", () => {
  media.change(true);  // before the first view is there
  media.change(false);
  show(viewOf(40));
  assert.equal(strip(), null);
  media.change(true);
  assert.ok(strip().includes("2 of 40 dependencies hidden"));
  media.change(false);
  assert.equal(strip(), null);
});

test("the strip keeps what it says already, with the lines above the cycles", () => {
  media.change(true);
  state.sticky = { label: "what a0 reaches" };
  show({ ...viewOf(40), cycles: [["a0", "b0"]] });
  const [focus, lines, cycles] = ["Focus:", "dependencies hidden", "Cycles at this level"].map((words) => strip().indexOf(words));
  assert.ok(focus >= 0 && focus < lines && lines < cycles);
  media.change(false);
  assert.ok(strip().includes("Focus:") && strip().includes("Cycles at this level") && !strip().includes("dependencies"));
});

test("a cycle in the notes lights its lines, also one to a component a package publishes", () => {
  // A workspace whose core publishes `ports` (ADR 0013): plugin's line lands on that box.
  const li = { dataset: { cycle: "0" } };
  page.notes = { ...element(), querySelectorAll: (query) => (query === "li[data-cycle]" ? [li] : []) };
  const box = (id, parent = null) => ({ id, name: id, kind: "package", parent });
  show({
    nodes: [box("core"), box("plugin"), box("core.ports", "core")],
    edges: [edge("core", "plugin", 1), edge("plugin", "core.ports", 1)],
    cycles: [["core", "plugin"]],
  });

  li.onclick();

  assert.deepEqual([...state.sticky.ids].sort(), ["core", "core.ports", "plugin"]);
  assert.deepEqual([...state.sticky.edges].sort(), ["core>plugin", "plugin>core.ports"]);
});
