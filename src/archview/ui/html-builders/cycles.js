// The cycles panel's HTML: each cycle at this level broken into the loops it is made of
// (../cycles.js), and the lines each of them lights up on the diagram.

/** @import { View, ViewEdge } from "../types" */
/** @import { TangleLine } from "../cycles.js" */

/**
 * @typedef {{ members: string[], lines: TangleLine[], drawn: ViewEdge[], loops: string[][], more: boolean }} Tangle
 *   one of a view's cycles, and the loops it is made of
 */

import { focusOf, loopSteps, loopsIn, tangleLines } from "../cycles.js";
import { cycleText, esc, plural } from "../text.js";

// Each of the view's cycles with its loops: {members, lines, drawn, loops, more}. `lines`
// go from member to member, `drawn` are the same lines as the diagram draws them: one
// can end on a component a package publishes (../cycles.js).
/**
 * @param {View} view
 * @returns {Tangle[]}
 */
export function tanglesIn(view) {
  return view.cycles.map((members) => {
    const lines = tangleLines(members, view.edges, view.nodes);
    return { members, lines, drawn: lines.map((l) => l.drawn), ...loopsIn(members, lines) };
  });
}

// The imports along each step of a loop of tangle `t`.
/** @type {(t: Tangle, loop: string[]) => number[]} */
export const loopImports = (t, loop) => loopSteps(loop, t.lines).map((step) => step.reduce((n, e) => n + e.count, 0));

// What a row lights on the diagram, as {ids, edges}: a loop its own lines, a whole
// cycle every line among its boxes, Highlight all every cycle's.
/** @type {(t: Tangle, loop: string[]) => { ids: Set<string>, edges: Set<string> }} */
export const loopFocus = (t, loop) => focusOf(loop, loopSteps(loop, t.lines).flat());
/** @param {Tangle} t */
export const tangleFocus = (t) => focusOf(t.members, t.drawn);
/** @param {Tangle[]} tangles */
export const allFocus = (tangles) => focusOf(tangles.flatMap((t) => t.members), tangles.flatMap((t) => t.drawn));

/**
 * @param {string[]} loop
 * @param {(id: string) => string} short
 */
export const loopText = (loop, short) => [...loop, loop[0]].map(short).join(" → ");

/** @param {Tangle[]} tangles */
export function cyclesTitle(tangles) {
  const total = tangles.reduce((n, t) => n + t.loops.length, 0);
  const more = tangles.some((t) => t.more);
  return `<h2>Cycles at this level</h2><div class="sub">${plural(tangles.length, "cycle")}, made of ${total}${more ? "+" : ""} ${total === 1 && !more ? "loop" : "loops"}</div>`;
}

// data-tangle and data-loop say which row is which: a heading is its whole cycle's row.
/**
 * @param {Tangle[]} tangles
 * @param {(id: string) => string} short
 */
export function cyclesHtml(tangles, short) {
  /** @type {(t: Tangle, loop: string[], i: number, j: number) => string} */
  const loopRow = (t, loop, i, j) => `<li class="cycle-row" data-tangle="${i}" data-loop="${j}">
         <div>${esc(loopText(loop, short))}</div>
         <div class="n">imports along it: ${loopImports(t, loop).join(", ")}</div></li>`;
  return `<p class="hint">The boxes are in an order that leaves few imports going up. Those are red, or orange when they also break a rule. Another order can be just as good.</p>
     <p class="cycles-head"><button id="cycles-all">Highlight all</button> <span class="hint">hover a loop to light it up, click to keep it lit</span></p>
     ${tangles.map((t, i) => `<section data-tangle="${i}">
       <h3 class="group cycle-row" data-tangle="${i}">${esc(cycleText(t.members, short))}</h3>
       <div class="hint loop-count">${t.more ? `the first ${t.loops.length} loops, shortest first` : plural(t.loops.length, "loop")}</div>
       <ul class="links loops">${t.loops.map((loop, j) => loopRow(t, loop, i, j)).join("")}</ul>
     </section>`).join("")}`;
}
