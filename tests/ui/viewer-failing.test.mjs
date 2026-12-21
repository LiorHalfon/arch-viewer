// A start that fails says why (app.js).
import assert from "node:assert/strict";
import { test } from "node:test";

import { openViewer } from "./page.mjs";

test("a server that does not answer is told instead of a blank page", async () => {
  const page = await openViewer({ answers: { project: new Error("no <package> here") }, options: "{not json" });
  assert.equal(page.text("#graph"), "Could not start: no <package> here");
  assert.equal(page.state.options.colour, "role", "options that cannot be read are the defaults");
});
