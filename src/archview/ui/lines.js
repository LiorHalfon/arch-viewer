// Which lines of a view are quiet: hidden until asked for, because a longer chain of
// lines already connects the same two boxes. A small view hides none.

import { edgeKey } from "./layout.js";

export const FEW_LINES = 30;  // a view with more lines than this hides the implied ones

// A line the plan adds or takes out, or that holds an import it does.
const inPlan = (edge) => [edge, ...edge.imports].some((item) => item.planned || item.removing);

const alwaysDrawn = (edge) => edge.main || edge.against || edge.violation || inPlan(edge);

// The edgeKeys of the quiet lines; none when `every` line is asked for.
export function quietLines(view, every = false) {
  if (every || view.edges.length <= FEW_LINES) return new Set();
  return new Set(view.edges.filter((e) => !alwaysDrawn(e)).map((e) => edgeKey(e.source, e.target)));
}

// What the header's button says, or null in a view with nothing to hide.
export function switchText(view, every) {
  const hidden = quietLines(view).size;
  if (!hidden) return null;
  return every ? "showing all" : `${hidden} hidden`;
}

// The quiet lines that are off the page right now: not one a pinned focus lights (`lit`
// is the `lines` map of focus.js's lit) and not the one whose panel is open.
export function stillHidden(quiet, lit = null, open = null) {
  return new Set([...quiet].filter((key) => key !== open && !lit?.get(key)?.related));
}
