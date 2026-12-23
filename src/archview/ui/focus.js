// Which boxes and lines a focus lights up, worked out without the DOM: a hovered box
// and its lines, a pinned group of boxes, or a loop that names its own lines. Also
// the walks behind "What it reaches" and "What reaches it".

/** @import { ViewEdge } from "./types" */

import { edgeKey } from "./layout.js";

/**
 * @typedef {{ strict?: boolean, root?: string | null, edges?: Set<string> | null }} Pinning
 *   how a pinned focus lights: see lit
 * @typedef {{ related: boolean, out: boolean, in: boolean }} Lighting  a line's classes
 */

// The box whose lines take the direction colours: the hovered one, or the one a focus was
// pinned on.
/**
 * @param {Set<string>} ids
 * @param {Pinning | null} pinned
 */
function followed(ids, pinned) {
  if (pinned) return pinned.root ?? null;
  return ids.size === 1 ? [...ids][0] : null;
}

// Whether a line lights up. A loop names its own lines: a line across it is not part of
// it. One box (`single`) lights every line it has, several only the lines between them.
/**
 * @param {Set<string>} ids
 * @param {Pinning | null} pinned
 * @param {boolean} single
 * @returns {(source: string, target: string) => boolean}
 */
function lights(ids, pinned, single) {
  const edges = pinned?.edges;
  if (edges) return (source, target) => edges.has(edgeKey(source, target));
  if (single) return (source, target) => ids.has(source) || ids.has(target);
  return (source, target) => ids.has(source) && ids.has(target);
}

// `lines` are the drawn lines ({source, target}), `ids` the boxes in focus, `pinned`
// the pinned focus or null while hovering: `strict` lights only the lines between the
// boxes, `edges` names the lines to light (edgeKeys), `root` the box whose lines take
// the direction colours. Gives each line's classes, by edgeKey, and the boxes to light.
/**
 * @param {{ source: string, target: string }[]} lines
 * @param {Set<string>} ids
 * @param {Pinning | null} [pinned]
 */
export function lit(lines, ids, pinned = null) {
  const single = ids.size === 1 && !pinned?.strict;
  const focus = followed(ids, pinned);
  const isLit = lights(ids, pinned, single);
  const shown = new Set(ids);
  /** @type {Map<string, Lighting>} */
  const classes = new Map();
  for (const { source, target } of lines) {
    const related = isLit(source, target);
    classes.set(edgeKey(source, target), { related, out: source === focus, in: target === focus });
    if (related && single) { shown.add(source); shown.add(target); }
  }
  return { lines: classes, boxes: shown };
}

// Every box `start` reaches along the edges (forward), or that reaches it, itself
// included.
/**
 * @param {ViewEdge[]} edges
 * @param {string} start
 * @param {boolean} forward
 */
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
/**
 * @param {ViewEdge[]} edges
 * @param {string} id
 */
export function neighbours(edges, id) {
  const ids = new Set([id]);
  edges.forEach((e) => { if (e.source === id) ids.add(e.target); if (e.target === id) ids.add(e.source); });
  return ids;
}
