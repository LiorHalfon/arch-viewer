import assert from "node:assert/strict";
import { test } from "node:test";

import { enableDrag, isDrag, layoutKey, loadMoved, saveMoved, STORE_KEY } from "../../src/archkeep/ui/drag.js";

function memory(initial = {}) {
  const data = { ...initial };
  return { getItem: (k) => (k in data ? data[k] : null), setItem: (k, v) => { data[k] = String(v); }, removeItem: (k) => { delete data[k]; }, data };
}

test("a drag starts past four pixels", () => {
  assert.equal(isDrag({ x: 0, y: 0 }, { x: 3, y: 0 }), false);
  assert.equal(isDrag({ x: 0, y: 0 }, { x: 4, y: 0 }), false);
  assert.equal(isDrag({ x: 0, y: 0 }, { x: 3, y: 3 }), true);
});

test("the view key names everything that changes the boxes", () => {
  assert.equal(layoutKey({ repo: "repo", project: "src", package: null, root: "src.webapp", externals: false, hideTests: true }), "repo|src||src.webapp|0|1");
  assert.equal(layoutKey({ repo: "ws", project: "ws", package: "core", root: "core", externals: true, hideTests: false }), "ws|ws|core|core|1|0");
});

test("saved boxes that are gone are ignored", () => {
  const storage = memory({ [STORE_KEY]: JSON.stringify({ v: { a: [1, 2], gone: [3, 4] } }) });
  const moved = loadMoved(storage, "v", new Set(["a", "b"]));
  assert.deepEqual([...moved], [["a", { x: 1, y: 2 }]]);
});

test("boxes saved for the old layout are not read, and are left where they are", () => {
  const old = JSON.stringify({ v: { a: [1, 2] } });
  const storage = memory({ "archkeep.layout.v1": old });
  assert.equal(loadMoved(storage, "v", new Set(["a"])).size, 0);
  saveMoved(storage, "v", new Map([["a", { x: 7, y: 8 }]]));
  assert.deepEqual(storage.data, { "archkeep.layout.v1": old, "archkeep.layout.v2": JSON.stringify({ v: { a: [7, 8] } }) });
});

test("boxes saved before the rename to archkeep are read until something is saved", () => {
  const old = JSON.stringify({ v: { a: [1, 2] } });
  const storage = memory({ "archview.layout.v2": old });
  assert.deepEqual([...loadMoved(storage, "v", new Set(["a"]))], [["a", { x: 1, y: 2 }]]);
  saveMoved(storage, "v", new Map([["a", { x: 7, y: 8 }]]));
  assert.deepEqual([...loadMoved(storage, "v", new Set(["a"]))], [["a", { x: 7, y: 8 }]]);
});

test("storage that throws or holds junk loads nothing", () => {
  const throwing = { getItem: () => { throw new Error("blocked"); } };
  assert.equal(loadMoved(throwing, "v", new Set(["a"])).size, 0);
  assert.equal(loadMoved(memory({ [STORE_KEY]: "{not json" }), "v", new Set(["a"])).size, 0);
  assert.equal(loadMoved(memory({ [STORE_KEY]: "null" }), "v", new Set(["a"])).size, 0);
  assert.equal(loadMoved(memory({ [STORE_KEY]: JSON.stringify({ v: { a: "x" } }) }), "v", new Set(["a"])).size, 0);
  assert.equal(loadMoved(null, "v", new Set(["a"])).size, 0);
});

test("saving nothing removes the view and keeps the others", () => {
  const storage = memory({ [STORE_KEY]: JSON.stringify({ v: { a: [1, 2] }, w: { b: [5, 6] } }) });
  saveMoved(storage, "v", new Map());
  assert.deepEqual(JSON.parse(storage.data[STORE_KEY]), { w: { b: [5, 6] } });
  saveMoved(storage, "v", new Map([["c", { x: 7, y: 8 }]]));
  assert.deepEqual(JSON.parse(storage.data[STORE_KEY]), { w: { b: [5, 6] }, v: { c: [7, 8] } });
});

// Just enough of an <svg> for enableDrag: listeners, a class list, and a box to hit.
function fakeSvg() {
  const listeners = {};
  const classes = new Set();
  return {
    classList: { add: (c) => classes.add(c), remove: (c) => classes.delete(c), contains: (c) => classes.has(c) },
    addEventListener: (type, fn) => { (listeners[type] ||= []).push(fn); },
    removeEventListener: () => {},
    fire: (type, e) => { for (const fn of listeners[type] || []) fn(e); },
  };
}
const box = { dataset: { id: "a" }, setPointerCapture: () => {} };
// A drop swallows the click that follows it on the page too.
globalThis.window ??= { addEventListener: () => {}, removeEventListener: () => {} };
const pointer = (x, buttons = 1) => ({ target: { closest: () => box }, button: 0, buttons, pointerId: 1, clientX: x, clientY: 0 });

test("a release the diagram never saw does not leave a drag behind", () => {
  const svg = fakeSvg();
  let moves = 0;
  enableDrag(svg, { toSvgPoint: (e) => ({ x: e.clientX, y: e.clientY }), onMove: () => { moves += 1; }, onDrop: () => {} });
  svg.fire("pointerdown", pointer(0));
  svg.fire("pointermove", pointer(20, 0));  // the button came up outside the svg
  svg.fire("pointermove", pointer(30, 0));
  assert.equal(moves, 0);
  assert.equal(svg.classList.contains("dragging"), false);
  svg.fire("pointerdown", pointer(0));
  svg.fire("pointermove", pointer(20, 1));
  assert.equal(moves, 1, "a real drag still moves");
});

test("a quick release on a trackpad drops the box where it was let go", () => {
  // Chrome on a Mac trackpad: a fast release sends a move with no button held at the
  // drop point, then the pointerup.
  const svg = fakeSvg();
  const drops = [];
  let cancels = 0;
  enableDrag(svg, {
    toSvgPoint: (e) => ({ x: e.clientX, y: e.clientY }), onMove: () => {},
    onDrop: (id, by) => drops.push([id, by]), onCancel: () => { cancels += 1; },
  });
  svg.fire("pointerdown", pointer(0));
  svg.fire("pointermove", pointer(20, 1));
  svg.fire("pointermove", pointer(30, 0));
  svg.fire("pointerup", pointer(30, 0));
  assert.deepEqual(drops, [["a", { x: 30, y: 0 }]]);
  assert.equal(cancels, 0);
  assert.equal(svg.classList.contains("dragging"), false);
});

test("storage that refuses a write does not throw", () => {
  const full = { getItem: () => null, setItem: () => { throw new Error("quota"); } };
  assert.doesNotThrow(() => saveMoved(full, "v", new Map([["a", { x: 1, y: 2 }]])));
  assert.doesNotThrow(() => saveMoved(null, "v", new Map()));
});

test("with Space held a press on a box leaves it where it is, for the stage to pan", () => {
  const svg = fakeSvg();
  let moves = 0, space = true;
  enableDrag(svg, { toSvgPoint: (e) => ({ x: e.clientX, y: e.clientY }), onMove: () => { moves += 1; }, onDrop: () => {}, panning: () => space });
  svg.fire("pointerdown", pointer(0));
  svg.fire("pointermove", pointer(20));
  assert.equal(moves, 0);
  space = false;
  svg.fire("pointerdown", pointer(0));
  svg.fire("pointermove", pointer(20));
  assert.equal(moves, 1, "without Space the box drags");
});

test("a pointer that is gone before it can be captured still drags", () => {
  const svg = fakeSvg();
  let moves = 0;
  enableDrag(svg, { toSvgPoint: (e) => ({ x: e.clientX, y: e.clientY }), onMove: () => { moves += 1; }, onDrop: () => {} });
  const gone = { ...box, setPointerCapture: () => { throw new Error("no such pointer"); } };
  svg.fire("pointerdown", { ...pointer(0), target: { closest: () => gone } });
  svg.fire("pointermove", pointer(20));
  assert.equal(moves, 1);
});
