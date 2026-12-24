import assert from "node:assert/strict";
import { test } from "node:test";

import { ago, needsCheck, next, stepsText } from "../../src/archview_hosted/site/text.js";

test("ago says how long, in the biggest whole unit", () => {
  assert.equal(ago(30), "just now");
  assert.equal(ago(-5), "just now");
  assert.equal(ago(60), "1 minute ago");
  assert.equal(ago(150), "2 minutes ago");
  assert.equal(ago(3600), "1 hour ago");
  assert.equal(ago(7200), "2 hours ago");
  assert.equal(ago(86400), "1 day ago");
  assert.equal(ago(172800), "2 days ago");
});

test("the steps show what is done, and how many files are being drawn", () => {
  const texts = (status) => stepsText(status).map((s) => s.text);
  const done = (status) => stepsText(status).map((s) => s.done);
  assert.deepEqual(texts({ state: "working", step: "drawing", files: 45 }),
    ["Found the repo", "Downloaded", "Drawing 45 files"]);
  assert.deepEqual(texts({ state: "working", step: "drawing", files: 1 }).at(-1), "Drawing 1 file");
  assert.deepEqual(texts({ state: "working", step: "found" }).at(-1), "Drawing");
  assert.deepEqual(done({ state: "waiting" }), [false, false, false]);
  assert.deepEqual(done({ state: "working", step: "found" }), [true, false, false]);
  assert.deepEqual(done({ state: "working", step: "downloaded", files: 9 }), [true, true, false]);
  assert.deepEqual(done({ state: "working", step: "drawing", files: 9 }), [true, true, false]);
});

test("a check is due after more than an hour", () => {
  assert.equal(needsCheck(1000, 1000 + 3600), false);
  assert.equal(needsCheck(1000, 1000 + 3601), true);
});

test("what to do with each answer, and with none at all", () => {
  assert.equal(next(null), "ask");
  assert.equal(next({ state: "waiting" }), "wait");
  assert.equal(next({ state: "working" }), "wait");
  assert.equal(next({ state: "ready", address: "/a/b" }), "open");
  assert.equal(next({ state: "none", html: "" }), "show");
});
