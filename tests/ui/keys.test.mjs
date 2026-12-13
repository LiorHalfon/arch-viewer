import assert from "node:assert/strict";
import { test } from "node:test";

import { keyAction } from "../../src/archview/ui/keys.js";

const key = (k, mods = {}) => ({ key: k, metaKey: false, ctrlKey: false, altKey: false, ...mods });

test("each shortcut asks for its action", () => {
  const asked = Object.fromEntries(["Escape", "u", "+", "=", "-", "0", "r", "t", "/"].map((k) => [k, keyAction(key(k))]));
  assert.deepEqual(asked, { Escape: "close", u: "up", "+": "zoom-in", "=": "zoom-in", "-": "zoom-out", 0: "fit", r: "reanalyze", t: "files", "/": "find" });
});

test("other keys ask for nothing", () => {
  for (const k of ["x", "U", "Enter", "toString", "constructor"]) assert.equal(keyAction(key(k)), null);
});

test("a key with Cmd, Ctrl or Alt held is left to the browser", () => {
  for (const mod of ["metaKey", "ctrlKey", "altKey"]) assert.equal(keyAction(key("0", { [mod]: true })), null);
});

test("a key typed into a text field is left to the field", () => {
  assert.equal(keyAction(key("/"), true), null);
  assert.equal(keyAction(key("Escape"), true), null);
});
