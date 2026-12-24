// The loops inside a tangle and the lines to light for it, for the cycles panel and
// the note under the map. A tangle (one of a view's `cycles`) is a strongly connected
// set of boxes; a loop is one way round it that visits no box twice. Seeing the loops
// one at a time shows which imports to cut.

/** @import { ViewEdge, ViewNode } from "./types" */

import { edgeKey } from "./layout.js";

/** @typedef {{ source: string, target: string, drawn: ViewEdge }} TangleLine  a line between two members */

const BUDGET = 200_000;  // search steps before a very dense tangle stops listing

// Where each box leads inside the tangle, as places in `names`, each once, in name order.
/**
 * @param {string[]} names
 * @param {{ source: string, target: string }[]} edges
 */
function targetsIn(names, edges) {
  const index = new Map(names.map((name, i) => [name, i]));
  /** @type {Set<number>[]} */
  const next = names.map(() => new Set());
  for (const { source, target } of edges) {
    const from = index.get(source), to = index.get(target);
    if (from !== undefined && to !== undefined && source !== target) next[from].add(to);
  }
  return next.map((targets) => [...targets].sort((a, b) => a - b));
}

// The loops among `members` along `edges` ({source, target}; edges leaving the
// tangle are ignored, and several between the same two members count as one),
// shortest first, then by name, each starting at its first member by name and listed
// without the return to it. At most `limit` of them; `more` says there were others.
/**
 * @param {Iterable<string>} members
 * @param {{ source: string, target: string }[]} edges
 */
export function loopsIn(members, edges, limit = 30) {
  const names = [...members].sort();
  const next = targetsIn(names, edges);
  /** @type {string[][]} */
  const loops = [];
  let steps = 0;
  const full = () => loops.length > limit || steps > BUDGET;
  // Paths of exactly `size` boxes from `start` through later names only, so each
  // loop is found once, from its first name.
  /** @type {(start: number, path: number[], onPath: Set<number>, size: number) => void} */
  const walk = (start, path, onPath, size) => {
    for (const to of next[path[path.length - 1]]) {
      if (full()) return;
      steps += 1;
      if (to === start && path.length === size) loops.push(path.map((i) => names[i]));
      else if (to > start && !onPath.has(to) && path.length < size) {
        onPath.add(to);
        path.push(to);
        walk(start, path, onPath, size);
        path.pop();
        onPath.delete(to);
      }
    }
  };
  for (let size = 2; size <= names.length && !full(); size += 1) {
    for (let start = 0; start < names.length && !full(); start += 1) walk(start, [start], new Set([start]), size);
  }
  return { loops: loops.slice(0, limit), more: full() };
}

// The lines among `members`, each from member to member, keeping the line as `drawn`.
// In a workspace a line can end on a component that a package publishes, a box drawn
// inside the package (ADR 0013): it counts as a line to that package.
/**
 * @param {Iterable<string>} members
 * @param {ViewEdge[]} edges
 * @param {ViewNode[]} nodes
 * @returns {TangleLine[]}
 */
export function tangleLines(members, edges, nodes) {
  const inside = new Set(members);
  const parent = new Map(nodes.map((n) => [n.id, n.parent]));
  /** @param {string} id */
  const member = (id) => {
    if (inside.has(id)) return id;
    const up = parent.get(id);
    return up && inside.has(up) ? up : null;
  };
  return edges.flatMap((drawn) => {
    const source = member(drawn.source), target = member(drawn.target);
    return source && target && source !== target ? [{ source, target, drawn }] : [];
  });
}

// For each step of `loop`, back to its start, the lines drawn for it: the `drawn` of
// the `lines` (from `tangleLines`) that take it.
/**
 * @param {string[]} loop
 * @param {TangleLine[]} lines
 */
export function loopSteps(loop, lines) {
  return loop.map((from, i) => {
    const to = loop[(i + 1) % loop.length];
    return lines.filter((l) => l.source === from && l.target === to).map((l) => l.drawn);
  });
}

// What to light for `drawn` lines among `members`: the boxes, with the ones the lines
// end on, since a component a package publishes is a box of its own, and the lines,
// by edgeKey.
/**
 * @param {Iterable<string>} members
 * @param {{ source: string, target: string }[]} drawn
 */
export function focusOf(members, drawn) {
  return {
    ids: new Set([...members, ...drawn.flatMap((e) => [e.source, e.target])]),
    edges: new Set(drawn.map((e) => edgeKey(e.source, e.target))),
  };
}
