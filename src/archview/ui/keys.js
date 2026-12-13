// The viewer's keyboard shortcuts: which key asks for what. app.js does the asking;
// nothing here touches the page, so Node can test it.

const KEYS = {
  Escape: "close",
  u: "up",
  "+": "zoom-in",
  "=": "zoom-in",
  "-": "zoom-out",
  0: "fit",
  r: "reanalyze",
  t: "files",
  "/": "find",
};

// What a keydown asks for, or null. A key held with Cmd, Ctrl or Alt belongs to the
// browser, and a key typed into a text field (`typing`) belongs to the field.
export function keyAction({ key, metaKey, ctrlKey, altKey }, typing = false) {
  if (metaKey || ctrlKey || altKey || typing) return null;
  return Object.hasOwn(KEYS, key) ? KEYS[key] : null;
}
