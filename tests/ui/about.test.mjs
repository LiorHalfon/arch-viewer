// The note a saved map opens in the side panel, titled by the snapshot.
import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { openAbout } from "../../src/archview/ui/report.js";
import { state } from "../../src/archview/ui/state.js";

let page;

beforeEach(() => {
  page = {};
  const element = () => ({ classList: { add() {}, remove() {} }, querySelectorAll: () => [] });
  globalThis.document = { getElementById: (id) => (page[id] ??= element()), querySelectorAll: () => [] };
});

test("the note is titled by the snapshot", () => {
  state.snapshot = { about: "<p>hi</p>", about_title: "About <this> map", answers: {} };
  openAbout();
  assert.equal(page["panel-title"].innerHTML, "<h2>About &lt;this&gt; map</h2>");
  assert.equal(page["panel-body"].innerHTML, "<p>hi</p>");
});

test("a demo's note keeps its old title", () => {
  state.snapshot = { about: "<p>hi</p>", answers: {} };
  openAbout();
  assert.equal(page["panel-title"].innerHTML, "<h2>About this demo</h2>");
});
