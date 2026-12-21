// The file drawer's rows.
import assert from "node:assert/strict";
import { test } from "node:test";

import { treeHead, treeHtml } from "../../../src/archview/ui/html-builders/tree.js";

const file = (id, fields) => ({ id, name: id.split(".").pop(), kind: "module", children: [], ...fields });
const tree = {
  id: "shop.orders", name: "orders", parent: "shop",
  children: [
    { ...file("shop.orders.checkout"), kind: "package", tangled: true, children: [file("shop.orders.checkout.cart", { abstract: true })] },
    file("shop.orders.history"),
    file("shop.orders.refunds", { planned: true }),
  ],
};
const drawn = (at = {}) => treeHtml(tree, { expanded: new Set(), current: null, suffix: ".py", ...at });
const names = (html) => [...html.matchAll(/class="name">(.*?)</g)].map((m) => m[1]);

test("a level lists its packages and files, under the way up", () => {
  assert.equal(treeHead(tree), '<span class="name" title="shop.orders">orders/</span>');
  assert.deepEqual(names(drawn()), ["..", "checkout/", "history.py", "refunds.py"]);
  assert.match(drawn(), /data-up="shop" title="Up to shop \(u\)"/);
  assert.match(drawn(), /aria-expanded="false"/);
  assert.match(drawn(), /title="open shop\.orders\.checkout"/);
  assert.match(drawn(), /title="source of shop\.orders\.history"/);
  assert.match(drawn(), /class="row module planned"[^>]* data-plan="add" title="shop\.orders\.refunds: planned, not built yet"/);
});

test("a package opened in place shows its files one step in, and the open file is marked", () => {
  const html = drawn({ expanded: new Set(["shop.orders.checkout"]), current: "shop.orders.checkout.cart" });
  assert.deepEqual(names(html), ["..", "checkout/", "cart.py", "history.py", "refunds.py"]);
  assert.match(html, /class="row module abstract current" style="--depth:1"/);
  assert.match(html, /aria-label="Collapse checkout">▾/);
});

test("the top has no way up, and an empty project says so", () => {
  assert.doesNotMatch(treeHtml({ ...tree, parent: null }, { expanded: new Set() }), /data-up/);
  assert.equal(treeHtml({ ...tree, parent: null, children: [] }, { expanded: new Set() }), '<p class="hint">Empty.</p>');
});
