// Which boxes and lines a focus lights up, worked out without the DOM: a hovered box
// and its lines, a pinned group of boxes, or a loop that names its own lines. Also
// the walks behind "What it reaches" and "What reaches it".

import { edgeKey } from "./layout.js";

// `lines` are the drawn lines ({source, target}), `ids` the boxes in focus, `pinned`
// the pinned focus or null while hovering: `strict` lights only the lines between the
// boxes, `edges` names the lines to light (edgeKeys), `root` the box whose lines take
// the direction colours. Gives each line's classes, by edgeKey, and the boxes to light.
export function lit(lines, ids, pinned = null) {
  const single = ids.size === 1 && !(pinned && pinned.strict);
  // Direction colours follow one box: the hovered one, or the one a focus was pinned on.
  const focus = !pinned && ids.size === 1 ? [...ids][0] : pinned?.root ?? null;
  const shown = new Set(ids);
  const classes = new Map();
  for (const { source, target } of lines) {
    // A loop names its own lines: a line across it is not part of it.
    const related = pinned?.edges
      ? pinned.edges.has(edgeKey(source, target))
      : single
        ? ids.has(source) || ids.has(target)
        : ids.has(source) && ids.has(target);
    classes.set(edgeKey(source, target), { related, out: focus !== null && source === focus, in: focus !== null && target === focus });
    if (related && single) { shown.add(source); shown.add(target); }
  }
  return { lines: classes, boxes: shown };
}

// Every box `start` reaches along the edges (forward), or that reaches it, itself
// included.
export function reach(edges, start, forward) {
  const seen = new Set([start]);
  const queue = [start];
  while (queue.length) {
    const id = queue.shift();
    for (const e of edges) {
      const [from, to] = forward ? [e.source, e.target] : [e.target, e.source];
      if (from === id && !seen.has(to)) { seen.add(to); queue.push(to); }
    }
  }
  return seen;
}

// A box and the boxes one line away, either way.
export function neighbours(edges, id) {
  const ids = new Set([id]);
  edges.forEach((e) => { if (e.source === id) ids.add(e.target); if (e.target === id) ids.add(e.source); });
  return ids;
}
