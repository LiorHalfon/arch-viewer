// The metrics panel's chart: every box of the view on Bob's instability /
// abstractness plane, the zones shaded, the main sequence dashed.

/** @import { View, ViewNode } from "./types" */

/**
 * @typedef {{ ids: string[], names: string[], I: number, A: number, x: number, y: number, text: string,
 *   label: { x: number, y: number, anchor: string, leader: boolean } | null }} Dot
 *   the boxes at one point of the chart, and where their label goes
 * @typedef {{ x0: number, x1: number, y: number }} Room  the room a placed label takes
 * @typedef {{ left: number, top: number, width: number, height: number, bottom: number, right: number }} Area
 */

import { esc } from "./text.js";

/** @type {Area} */
export const AREA = { left: 44, top: 12, width: 268, height: 232, bottom: 40, right: 18 };

const OFFSETS = [0, -12, 12, -24, 24, -36, -48];
/** @param {number} v */
const n = (v) => Number(v.toFixed(2));
/** @param {number} i */
const X = (i) => AREA.left + i * AREA.width;
/** @param {number} a */
const Y = (a) => AREA.top + (1 - a) * AREA.height;
/** @param {string} text */
const labelWidth = (text) => text.length * 6.2 + 2;

/** @typedef {ViewNode & { instability: number, abstractness: number }} Plotted */

/**
 * @param {ViewNode} b
 * @returns {b is Plotted}
 */
const plottable = (b) => b.kind !== "external" && Number.isFinite(b.instability) && Number.isFinite(b.abstractness);

/**
 * @param {View} view
 * @returns {Dot[]}
 */
function groupDots(view) {
  const plotted = view.nodes.filter(plottable);
  /** @type {Map<string, Plotted[]>} */
  const byPoint = new Map();
  for (const b of plotted) {
    const key = `${b.instability},${b.abstractness}`;
    byPoint.set(key, [...(byPoint.get(key) || []), b]);
  }
  return [...byPoint.values()].map((group) => {
    const boxes = group.sort((a, b) => a.name.localeCompare(b.name) || a.id.localeCompare(b.id));
    const [first] = boxes;
    return {
      ids: boxes.map((b) => b.id),
      names: boxes.map((b) => b.name),
      I: first.instability,
      A: first.abstractness,
      x: X(first.instability),
      y: Y(first.abstractness),
      text: boxes.length > 1 ? `${first.name} +${boxes.length - 1}` : first.name,
      label: null,
    };
  });
}

/**
 * @param {Dot} d
 * @param {Dot[]} dots
 * @param {Room[]} placed
 * @param {number} x0
 * @param {number} w
 * @param {number} y
 * @param {Area} area
 */
function fits(d, dots, placed, x0, w, y, area) {
  if (y < area.top + 9 || y > area.top + area.height + 4) return false;
  if (placed.some((p) => x0 < p.x1 && x0 + w > p.x0 && Math.abs(y - p.y) < 12)) return false;
  return !dots.some((o) => o !== d && Math.abs(o.x - (x0 + w / 2)) < w / 2 + 4 && Math.abs(o.y - (y - 4)) < 7);
}

// A dot's label on one side of it (`anchor`) and the room it takes, or null where it
// does not fit.
/**
 * @param {Dot} d
 * @param {string} anchor
 * @param {Dot[]} dots
 * @param {Room[]} placed
 * @param {Area} area
 */
function labelBeside(d, anchor, dots, placed, area) {
  const w = labelWidth(d.text);
  const x0 = anchor === "start" ? d.x + 9 : d.x - 9 - w;
  if (x0 < 2 || x0 + w > area.left + area.width + area.right) return null;
  const dy = OFFSETS.find((o) => fits(d, dots, placed, x0, w, d.y + 4 + o, area));
  if (dy === undefined) return null;
  const y = d.y + 4 + dy;
  return { label: { x: anchor === "start" ? d.x + 9 : d.x - 9, y, anchor, leader: dy !== 0 }, room: { x0, x1: x0 + w, y } };
}

// Beside the dot, nudged up or down past earlier labels; a label that fits
// nowhere stays null and the dot shows its name on hover only.
/**
 * @param {Dot[]} dots
 * @param {Area} [area]
 */
export function placeLabels(dots, area = AREA) {
  /** @type {Room[]} */
  const placed = [];
  for (const d of [...dots].sort((a, b) => a.y - b.y || a.x - b.x)) {
    const [side, other] = d.x > area.left + area.width * 0.62 ? ["end", "start"] : ["start", "end"];
    const found = labelBeside(d, side, dots, placed, area) ?? labelBeside(d, other, dots, placed, area);
    if (!found) continue;
    d.label = found.label;
    placed.push(found.room);
  }
  return dots;
}

/**
 * @param {Dot} d
 * @param {number} i
 */
function dotSvg(d, i) {
  /** @param {number} v */
  const two = (v) => Number(v).toFixed(2);
  const left = d.x > AREA.left + AREA.width * 0.62;
  const leader = d.label?.leader ? `<line x1="${n(d.x)}" y1="${n(d.y)}" x2="${n(d.label.x + (d.label.anchor === "start" ? -2 : 2))}" y2="${n(d.label.y - 4)}"/>` : "";
  const label = d.label ? `<text class="lab" x="${n(d.label.x)}" y="${n(d.label.y)}" text-anchor="${d.label.anchor}">${esc(d.text)}</text>` : "";
  return `<g class="dot" data-i="${i}"><circle class="hit" cx="${n(d.x)}" cy="${n(d.y)}" r="11"/>${leader}`
    + `<circle class="mark" cx="${n(d.x)}" cy="${n(d.y)}" r="${d.ids.length > 1 ? 6.5 : 5}"/>${label}`
    + `<text class="hov" x="${n(left ? d.x - 9 : d.x + 9)}" y="${n(d.y - 9)}" text-anchor="${left ? "end" : "start"}">${esc(d.names.join(", "))} · I ${two(d.I)}, A ${two(d.A)}</text></g>`;
}

/**
 * @param {View} view
 * @param {number} threshold
 */
export function chartSvg(view, threshold) {
  const dots = placeLabels(groupDots(view));
  const t = threshold;
  /** @param {number[][]} pts */
  const poly = (pts) => pts.map(([i, a]) => `${n(X(i))},${n(Y(a))}`).join(" ");
  const { left, top, width, height, bottom, right } = AREA;
  const ticks = [0, 0.5, 1].map((v) => `<text class="ax" x="${n(X(v))}" y="${top + height + 15}" text-anchor="middle">${v}</text>`
    + `<text class="ax" x="${left - 7}" y="${n(Y(v) + 4)}" text-anchor="end">${v}</text>`).join("");
  const empty = dots.length ? "" : `<text class="empty" x="${left + width / 2}" y="${top + height / 2}" text-anchor="middle">No box in this view has both numbers to plot.</text>`;
  const svg = `<svg class="metrics-chart" viewBox="0 0 ${left + width + right} ${top + height + bottom}" role="img" aria-label="Boxes in this view by instability and abstractness">`
    + `<polygon class="pain" points="${poly([[0, 0], [1 - t, 0], [0, 1 - t]])}"/>`
    + `<polygon class="useless" points="${poly([[1, 1], [t, 1], [1, t]])}"/>`
    + `<rect class="frame" x="${left}" y="${top}" width="${width}" height="${height}"/>`
    + `<line class="seq" x1="${X(0)}" y1="${Y(1)}" x2="${X(1)}" y2="${Y(0)}"/>${ticks}`
    + `<text class="axl" x="${left + width / 2}" y="${top + height + 32}" text-anchor="middle">instability, I →</text>`
    + `<text class="axl" transform="translate(13 ${top + height / 2}) rotate(-90)" text-anchor="middle">abstractness, A →</text>`
    + `${dots.map(dotSvg).join("")}${empty}</svg>`;
  return { svg, dots };
}
