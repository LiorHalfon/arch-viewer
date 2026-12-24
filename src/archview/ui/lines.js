// Which lines of a view are quiet: hidden until asked for, because a longer chain of
// lines already connects the same two boxes. A small view hides none.

/** @import { View } from "./types" */

import { alwaysDrawn, edgeKey } from "./layout.js";

export const FEW_LINES = 30;  // a view with more lines than this hides the implied ones

// The edgeKeys of the quiet lines; none when `every` line is asked for.
/** @param {View} view */
export function quietLines(view, every = false) {
  if (every || view.edges.length <= FEW_LINES) return new Set();
  return new Set(view.edges.filter((e) => !alwaysDrawn(e)).map((e) => edgeKey(e.source, e.target)));
}

// What the header's button says, or null in a view with nothing to hide.
/**
 * @param {View} view
 * @param {boolean} every
 */
export function switchText(view, every) {
  const hidden = quietLines(view).size;
  if (!hidden) return null;
  return every ? "showing all" : `${hidden} hidden`;
}

// What a click on that button does, or why the lines are hidden.
/** @param {boolean} every */
export const switchTitle = (every) => (every
  ? "Hide the lines that a longer chain of imports already makes."
  : "A longer chain of imports already connects these boxes. Point at a box to see all of its lines.");

// The same for the strip under the map, which says it where the header has no room for its
// numbers: the words and the button, or null.
/**
 * @param {View} view
 * @param {boolean} every
 */
export function stripText(view, every) {
  const hidden = quietLines(view).size, all = view.edges.length;
  if (!hidden) return null;
  return every
    ? { words: `Showing all ${all} dependencies`, button: `Hide ${hidden}` }
    : { words: `${hidden} of ${all} dependencies hidden`, button: "Show all" };
}

// The quiet lines that are off the page right now: not one a pinned focus lights (`lit`
// is the `lines` map of focus.js's lit) and not the one whose panel is open.
/**
 * @param {Set<string>} quiet
 * @param {Map<string, { related: boolean }> | null} [lit]
 * @param {string | null} [open]
 */
export function stillHidden(quiet, lit = null, open = null) {
  return new Set([...quiet].filter((key) => key !== open && !lit?.get(key)?.related));
}
