// The stage the drawing sits on: its zoom, where the drawing sits in it, and the room
// it pans in (zoom.js holds the arithmetic). Every root keeps its own zoom and place,
// so Back returns to where you were. Also the zoom buttons, the wheel, the pan, Space
// as the hand, and the "?" card that lists the shortcuts (ADR 0026).

import { modifier, shortcuts } from "./keys.js";
import { placeKey } from "./navigation.js";
import { $, centre, shownLayout, state } from "./state.js";
import { esc } from "./text.js";
import { hideCard } from "./widgets.js";
import { boxesOnScreen, clampZoom, enablePan, fitZoom as fitting, homeAt as home, keepOneBox, panRoom, wheelFactor, wheelZooms, zoomAround } from "./zoom.js";

// `userAgentData` is in Chromium only, so the DOM types leave it out.
const agent = /** @type {Navigator & { userAgentData?: { platform: string } }} */ (navigator);
const MAC = /mac|iphone|ipad|ipod/i.test(agent.userAgentData?.platform || agent.platform || "");

const stageSize = () => ({ w: $("stage").clientWidth, h: $("stage").clientHeight });

export const fitZoom = () => fitting(state.natural, stageSize());

// Size the drawing for `zoom`, keeping the point under `anchor` (stage pixels, the
// stage's middle by default) where it is.
/**
 * @param {number} zoom
 * @param {{ x: number, y: number }} [anchor]
 */
export function setZoom(zoom, anchor) {
  const svg = $("graph").querySelector("svg");
  if (!svg) return frame();
  const stage = $("stage");
  const next = clampZoom(zoom);
  const at = zoomAround(drawingAt(), anchor || { x: stage.clientWidth / 2, y: stage.clientHeight / 2 }, next / state.zoom);
  state.zoom = next;
  svg.style.width = `${state.natural.w * next}px`;
  svg.style.height = `${state.natural.h * next}px`;
  frame(at);
}

// Where the drawing's top-left corner is, in pixels from the stage's top-left.
export function drawingAt() {
  const stage = $("stage");
  const room = state.room || { left: 0, top: 0 };
  return { x: room.left - stage.scrollLeft, y: room.top - stage.scrollTop };
}

// Where a view opens and Fit puts it: centred across, near the top.
export const homeAt = () => home($("stage").clientWidth, state.natural.w * state.zoom);

/** @param {{ x: number, y: number }} box the drawing's viewBox */
const boxes = (box) => boxesOnScreen(shownLayout().nodes, centre, box, state.zoom);

// Give the drawing room to pan until one box is left on the stage (zoom.js), and put
// its top-left corner at `at`; the scroll range is the limit. No drawing, no room.
/** @param {{ x: number, y: number }} [at] */
export function frame(at) {
  const stage = $("stage"), graph = $("graph");
  if (!at || !state.box || !graph.querySelector("svg")) {
    state.room = null;
    graph.style.padding = "";
    stage.scrollLeft = 0;
    stage.scrollTop = 0;
    return;
  }
  const z = state.zoom, on = stageSize(), shown = boxes(state.box);
  const room = panRoom(shown, { w: state.natural.w * z, h: state.natural.h * z }, on);
  state.room = room;
  graph.style.padding = `${room.top}px ${room.right}px ${room.bottom}px ${room.left}px`;
  const kept = keepOneBox(at, shown, on);
  stage.scrollLeft = room.left - kept.x;
  stage.scrollTop = room.top - kept.y;
}

// A pan or a scroll into a corner of the room that shows no whole box comes back to
// the nearest place that shows one.
function keepABoxInView() {
  if (!state.room || !state.box) return;
  const stage = $("stage"), at = drawingAt();
  const kept = keepOneBox(at, boxes(state.box), stageSize());
  if (Math.abs(kept.x - at.x) < 0.5 && Math.abs(kept.y - at.y) < 0.5) return;
  stage.scrollLeft = state.room.left - kept.x;
  stage.scrollTop = state.room.top - kept.y;
}

// Cmd or Ctrl with the wheel, and a pinch, zoom around the pointer rather than the
// middle of the stage; the page itself does not zoom. The wheel alone scrolls the
// stage, which pans.
/** @param {WheelEvent} e */
function zoomAtPointer(e) {
  if (!wheelZooms(e) || !$("graph").querySelector("svg")) return;
  e.preventDefault();
  hideCard();
  const stage = $("stage").getBoundingClientRect();
  setZoom(state.zoom * wheelFactor(e), { x: e.clientX - stage.left, y: e.clientY - stage.top });
}

// Keep the zoom and where the drawing sat, for when this place is shown again.
export function rememberPlace() {
  if (!state.root) return;
  if (!$("stage").querySelector("svg")) return;
  state.places.set(placeKey(state.package, state.root), { zoom: state.zoom, at: drawingAt() });
}

// Space held: every press on the stage pans, boxes included, under a hand cursor.
export const handHeld = () => $("stage").classList.contains("hand");

/** @param {boolean} on */
export function hand(on) {
  $("stage").classList.toggle("hand", on);
}

// The "?" card beside the stage: the keys and the mouse, as this system prints them.
export function toggleHelp(open = $("keys-help").hidden) {
  const card = $("keys-help");
  if (open) {
    const rows = shortcuts({ mac: MAC, snapshot: !!state.snapshot }).map(({ keys, what }) =>
      `<dt>${keys.map((k) => `<kbd>${esc(k)}</kbd>`).join(" ")}</dt><dd>${esc(what)}</dd>`).join("");
    card.innerHTML = `<div class="lh">Keyboard and mouse</div><dl>${rows}</dl>`;
  }
  card.hidden = !open;
  $("keys-button").setAttribute("aria-expanded", String(open));
}

export function bindZoomButtons() {
  const cmd = modifier(MAC);
  $("zoom-in").title = `Zoom in (${cmd} + or +; ${cmd} scroll or pinch zooms at the pointer)`;
  $("zoom-out").title = `Zoom out (${cmd} − or −)`;
  $("zoom-fit").title = `Fit to window (${cmd} 0 or 0)`;
  $("keys-button").onclick = () => toggleHelp();
  $("zoom-in").onclick = () => setZoom(state.zoom * 1.25);
  $("zoom-out").onclick = () => setZoom(state.zoom / 1.25);
  $("zoom-fit").onclick = () => {
    setZoom(fitZoom());
    frame(homeAt());
  };
}

export function bindStage() {
  const stage = $("stage");
  stage.addEventListener("wheel", zoomAtPointer, { passive: false });
  enablePan(stage, { hand: handHeld });
  // Space comes up where the page cannot see it when the window loses focus.
  addEventListener("keyup", (e) => { if (e.key === " ") hand(false); });
  addEventListener("blur", () => hand(false));
  stage.addEventListener("scroll", keepABoxInView, { passive: true });
  // The panel, the drawer or the window changed the stage's size: the room follows.
  /** @type {string | null} */
  let size = null;
  new ResizeObserver(() => {
    const now = `${stage.clientWidth}x${stage.clientHeight}`;
    if (now !== size && state.room) frame(drawingAt());
    size = now;
  }).observe(stage);
}
