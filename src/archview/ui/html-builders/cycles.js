// The cycles panel's HTML: each cycle at this level broken into the loops it is made of
// (../cycles.js), and the lines each of them lights up on the diagram.

import { loopsIn } from "../cycles.js";
import { edgeKey } from "../layout.js";
import { cycleText, esc, plural } from "../text.js";

// Each of the view's cycles with its loops: {members, loops, more}.
export const tanglesIn = (view) => view.cycles.map((members) => ({ members, ...loopsIn(members, view.edges) }));

// The lines a loop goes along, and the lines between a set of boxes, as edgeKeys.
export const loopKeys = (loop) => loop.map((id, i) => edgeKey(id, loop[(i + 1) % loop.length]));
export const linesAmong = (edges, members) => edges.filter((e) => members.has(e.source) && members.has(e.target)).map((e) => edgeKey(e.source, e.target));

export const loopText = (loop, short) => [...loop, loop[0]].map(short).join(" → ");

export function cyclesTitle(tangles) {
  const total = tangles.reduce((n, t) => n + t.loops.length, 0);
  const more = tangles.some((t) => t.more);
  return `<h2>Cycles at this level</h2><div class="sub">${plural(tangles.length, "cycle")}, made of ${total}${more ? "+" : ""} ${total === 1 && !more ? "loop" : "loops"}</div>`;
}

// data-tangle and data-loop say which row is which: a heading is its whole cycle's row.
export function cyclesHtml(tangles, edges, short) {
  const counts = new Map(edges.map((e) => [edgeKey(e.source, e.target), e.count]));
  const loopRow = (loop, i, j) => `<li class="cycle-row" data-tangle="${i}" data-loop="${j}">
         <div>${esc(loopText(loop, short))}</div>
         <div class="n">imports along it: ${loopKeys(loop).map((k) => counts.get(k)).join(", ")}</div></li>`;
  return `<p class="hint">The boxes are in an order that leaves few imports going up. Those are red, or orange when they also break a rule. Another order can be just as good.</p>
     <p class="cycles-head"><button id="cycles-all">Highlight all</button> <span class="hint">hover a loop to light it up, click to keep it lit</span></p>
     ${tangles.map((t, i) => `<section data-tangle="${i}">
       <h3 class="group cycle-row" data-tangle="${i}">${esc(cycleText(t.members, short))}</h3>
       <div class="hint loop-count">${t.more ? `the first ${t.loops.length} loops, shortest first` : plural(t.loops.length, "loop")}</div>
       <ul class="links loops">${t.loops.map((loop, j) => loopRow(loop, i, j)).join("")}</ul>
     </section>`).join("")}`;
}
