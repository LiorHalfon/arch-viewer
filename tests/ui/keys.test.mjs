import assert from "node:assert/strict";
import { test } from "node:test";

import { keyAction, modifier, shortcuts } from "../../src/archview/ui/keys.js";

const key = (k, mods = {}) => ({ key: k, metaKey: false, ctrlKey: false, altKey: false, ...mods });

test("each shortcut asks for its action", () => {
  const asked = Object.fromEntries(["Escape", "u", "+", "=", "-", "0", "r", "t", "/", "?", " "].map((k) => [k, keyAction(key(k))]));
  assert.deepEqual(asked, { Escape: "close", u: "up", "+": "zoom-in", "=": "zoom-in", "-": "zoom-out", 0: "fit", r: "reanalyze", t: "files", "/": "find", "?": "help", " ": "hand" });
});

test("other keys ask for nothing", () => {
  for (const k of ["x", "U", "Enter", "toString", "constructor"]) assert.equal(keyAction(key(k)), null);
});

test("Cmd or Ctrl with + = − 0 zooms and fits, as in Figma and Miro", () => {
  for (const mod of ["metaKey", "ctrlKey"]) {
    const asked = ["+", "=", "-", "0"].map((k) => keyAction(key(k, { [mod]: true })));
    assert.deepEqual(asked, ["zoom-in", "zoom-in", "zoom-out", "fit"]);
  }
});

test("every other key with Cmd or Ctrl stays the browser's", () => {
  // Cmd R reloads, Cmd T opens a tab, Cmd U shows the source, Ctrl / and Space have their own meanings
  for (const mod of ["metaKey", "ctrlKey"]) {
    for (const k of ["r", "t", "u", "/", "?", " ", "Escape"]) assert.equal(keyAction(key(k, { [mod]: true })), null, `${mod} ${k}`);
  }
});

test("a key with Alt held is left to the browser", () => {
  for (const k of ["0", "+", " ", "/"]) assert.equal(keyAction(key(k, { altKey: true })), null);
  assert.equal(keyAction(key("0", { altKey: true, metaKey: true })), null);
});

test("a key typed into a text field is left to the field, zoom keys too", () => {
  for (const k of ["/", "Escape", " ", "?", "0"]) assert.equal(keyAction(key(k), "text"), null);
  assert.equal(keyAction(key("=", { metaKey: true }), "text"), null);
});

test("a focused button keeps Space; the other shortcuts still work there", () => {
  assert.equal(keyAction(key(" "), "control"), null);
  assert.equal(keyAction(key("0", { ctrlKey: true }), "control"), "fit");
  assert.equal(keyAction(key("t"), "control"), "files");
});

test("the list names the Mac's key on a Mac and Ctrl elsewhere", () => {
  assert.equal(modifier(true), "⌘");
  assert.equal(modifier(false), "Ctrl");
  assert.deepEqual(shortcuts({ mac: true })[0].keys, ["⌘ +", "⌘ −"]);
  assert.deepEqual(shortcuts()[1].keys, ["Ctrl 0"]);
});

test("the list has every key the viewer answers, and no Reanalyze on a snapshot", () => {
  const listed = (opts) => shortcuts(opts).flatMap((row) => row.keys);
  for (const k of ["/", "t", "u", "r", "Esc", "?", "scroll", "pinch", "Space drag", "middle drag"]) assert.ok(listed().includes(k), k);
  assert.ok(!listed({ snapshot: true }).includes("r"));
  assert.ok(shortcuts().every(({ keys, what }) => keys.length && what));
});
