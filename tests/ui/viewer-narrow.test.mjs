// The viewer on a phone's width (V22): the diagram comes first.
import assert from "node:assert/strict";
import { test } from "node:test";

import { openViewer } from "./page.mjs";

test("a narrow start has no drawer and no legend, and keeps what was saved for a wide one", async () => {
  const page = await openViewer({ narrow: true, options: { tree: true, legend: true } });
  assert.equal(page.$("tree").hidden, true);
  assert.equal(page.$("legend").hidden, true);
  assert.ok(page.$("more").contains(page.$("fold")), "the buttons are in the ⋯ menu");
  const saved = () => JSON.parse(page.window.localStorage.getItem("archview.options"));

  page.click('#legend [data-scheme="zone"]');
  assert.deepEqual([saved().tree, saved().legend, saved().colour], [true, true, "zone"]);
  page.click("#tree-toggle");
  page.click("#tree-toggle");
  assert.deepEqual([saved().tree, saved().legend], [false, true], "closed by hand, so closed");
});
