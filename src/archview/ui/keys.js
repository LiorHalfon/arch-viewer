// The viewer's keyboard shortcuts: which key asks for what, and the list the "?" card
// shows (ADR 0026). app.js does the asking; nothing here touches the page, so Node can
// test it.

/** @type {Record<string, string>} */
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
  "?": "help",
  " ": "hand",
};

// Held with Cmd (Ctrl off a Mac): the zoom keys of Figma and Miro, which would
// otherwise zoom the whole page. Every other key with Cmd or Ctrl stays the browser's.
/** @type {Record<string, string>} */
const COMMAND_KEYS = {
  "+": "zoom-in",
  "=": "zoom-in",
  "-": "zoom-out",
  0: "fit",
};

/** @param {{ metaKey: boolean, ctrlKey: boolean }} held */
const keysHeldWith = ({ metaKey, ctrlKey }) => (metaKey || ctrlKey ? COMMAND_KEYS : KEYS);

// What a keydown asks for, or null. `focus` is where the key lands: "text" (a text
// field, whose keys are all its own), "control" (a button, link or menu, which keeps
// Space) or "page". A key held with Alt belongs to the browser.
/**
 * @param {Pick<KeyboardEvent, "key" | "altKey" | "metaKey" | "ctrlKey">} event
 * @param {string} [focus]
 */
export function keyAction(event, focus = "page") {
  if (event.altKey || focus === "text") return null;
  const keys = keysHeldWith(event);
  if (!Object.hasOwn(keys, event.key)) return null;
  if (event.key === " " && focus === "control") return null;
  return keys[event.key];
}

// The modifier's name as a Mac or another system's keyboard prints it.
/** @param {boolean} mac */
export const modifier = (mac) => (mac ? "⌘" : "Ctrl");

// The "?" card: each row's key chords and what they do. A snapshot (ADR 0022) has no
// Reanalyze.
/** @param {{ mac?: boolean, snapshot?: boolean }} [options] */
export function shortcuts({ mac = false, snapshot = false } = {}) {
  const cmd = modifier(mac);
  return [
    { keys: [`${cmd} +`, `${cmd} −`], what: "zoom in, zoom out (+ and − work too)" },
    { keys: [`${cmd} 0`], what: "fit the view (0 works too)" },
    { keys: [`${cmd} scroll`, "pinch"], what: "zoom at the pointer" },
    { keys: ["scroll"], what: "pan" },
    { keys: ["Space drag", "middle drag"], what: "pan, over boxes too" },
    { keys: ["drag the background"], what: "pan" },
    { keys: ["/"], what: "find a package or module" },
    { keys: ["t"], what: "show or hide the files" },
    { keys: ["u"], what: "up one level" },
    ...(snapshot ? [] : [{ keys: ["r"], what: "reanalyze" }]),
    { keys: ["Esc"], what: "close the panel or this list" },
    { keys: ["?"], what: "this list" },
  ];
}
