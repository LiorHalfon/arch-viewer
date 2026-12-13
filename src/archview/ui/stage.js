// The stage the drawing sits on: its zoom, where the drawing sits in it, and the room
// it pans in (zoom.js holds the arithmetic). Every root keeps its own zoom and place,
// so Back returns to where you were. Also the zoom buttons, the wheel and the pan.

import { placeKey } from "./navigation.js";
import { $, centre, state } from "./state.js";
import { hideCard } from "./widgets.js";
import { boxesOnScreen, clampZoom, enablePan, fitZoom as fitting, homeAt as home, keepOneBox, panRoom, wheelFactor, zoomAround } from "./zoom.js";

const stageSize = () => ({ w: $("stage").clientWidth, h: $("stage").clientHeight });

export const fitZoom = () => fitting(state.natural, stageSize());

// Size the drawing for `zoom`, keeping the point under `anchor` (stage pixels, the
// stage's middle by default) where it is.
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

const boxes = () => boxesOnScreen(state.layout.nodes, centre, state.box, state.zoom);

// Give the drawing room to pan until one box is left on the stage (zoom.js), and put
// its top-left corner at `at`; the scroll range is the limit. No drawing, no room.
export function frame(at) {
  const stage = $("stage"), graph = $("graph");
  if (!at || !state.box || !graph.querySelector("svg")) {
    state.room = null;
    graph.style.padding = "";
    stage.scrollLeft = 0;
    stage.scrollTop = 0;
    return;
  }
  const z = state.zoom, on = stageSize(), shown = boxes();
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
  const kept = keepOneBox(at, boxes(), stageSize());
  if (Math.abs(kept.x - at.x) < 0.5 && Math.abs(kept.y - at.y) < 0.5) return;
  stage.scrollLeft = state.room.left - kept.x;
  stage.scrollTop = state.room.top - kept.y;
}

// The wheel and a pinch zoom around the pointer rather than the middle of the stage.
function zoomAtPointer(e) {
  if (!$("graph").querySelector("svg")) return;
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

export function bindZoomButtons() {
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
  enablePan(stage);
  stage.addEventListener("scroll", keepABoxInView, { passive: true });
  // The panel, the drawer or the window changed the stage's size: the room follows.
  let size = null;
  new ResizeObserver(() => {
    const now = `${stage.clientWidth}x${stage.clientHeight}`;
    if (now !== size && state.room) frame(drawingAt());
    size = now;
  }).observe(stage);
}
