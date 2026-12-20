// The header's count of hidden lines and the View menu's checkbox: one option, two
// controls, on a page that is only as real as they need.
import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { state } from "../../src/archview/ui/state.js";
import { bindMenus, stats } from "../../src/archview/ui/toolbar.js";
import { edge } from "./support.mjs";

let page, saved;

const element = () => ({
  style: { setProperty() {} }, classList: { add() {}, remove() {}, toggle() {} }, setAttribute() {},
  querySelector: () => null, querySelectorAll: () => [],
});

// `total` lines, the first two of them implied.
const viewOf = (total) => ({
  nodes: [], cycles: [], project: "shop", separator: ".",
  edges: Array.from({ length: total }, (_, i) => edge(`a${i}`, `b${i}`, 1, { main: i > 1 })),
});
const show = (view) => { state.view = view; stats(view); };
const pick = (checked) => { page["opt-lines"].checked = checked; page["opt-lines"].onchange(); };

beforeEach(() => {
  page = {};
  saved = {};
  globalThis.document = { getElementById: (id) => (page[id] ??= element()), querySelectorAll: () => [] };
  Object.defineProperty(globalThis, "localStorage", { configurable: true, writable: true, value: { setItem: (key, value) => { saved[key] = JSON.parse(value); } } });
  page["opt-lines-row"] = element();
  state.project = { project: "shop", separator: ".", warnings: [] };
  state.options.everyLine = false;
  state.held = {};
  bindMenus({ onFilter: () => assert.fail("hiding lines does not fit the view again") });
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
