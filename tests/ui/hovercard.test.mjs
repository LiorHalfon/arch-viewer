import assert from "node:assert/strict";
import { test } from "node:test";

import { cardLeft } from "../../src/archview/ui/widgets.js";

// A host 560 px wide starting at x 260, as the shop's checkout has it with a file open.
const host = { left: 260, width: 560 };
const box = (left, right) => ({ left, right });

test("a card goes on the box's right when it fits there", () => {
  assert.equal(cardLeft(box(300, 360), host, 250), 360 - 260 + 10);
});

test("a card goes on the box's left when only the left has room", () => {
  assert.equal(cardLeft(box(700, 760), host, 250), 700 - 260 - 250 - 10);
});

test("with room on neither side, a card takes the side with more and stays off the box", () => {
  // The video's shot: 8.5 px short on the right, 50 px short on the left.
  const shipping = box(478.37, 560.52);
  const left = cardLeft(shipping, host, 250);
  assert.equal(left, 560 - 250 - 8);
  assert.ok(left + host.left >= shipping.right, "the card starts right of the box");
  // The mirror image: more room on the left.
  assert.equal(cardLeft(box(519.48, 601.63), host, 250), 8);
});

test("a card wider than its host keeps its left edge in the host", () => {
  assert.equal(cardLeft(box(400, 460), host, 600), 8);
});
