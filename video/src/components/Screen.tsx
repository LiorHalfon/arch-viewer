import { Img, staticFile, useCurrentFrame } from "remotion";
import { type Place, shots as captured, VIEWPORT } from "../generated/ui";
import { ramp } from "../motion";
import { colour } from "../theme";
import type { Point } from "./Graph";
import { Keycap, Pointer, Ripple } from "./Pointer";

// What the viewer showed at each step of scripts/capture.mjs, and where things sat on it,
// in CSS pixels of the captured window.
export const shot = (name: string) => {
  const found = captured.find((s) => s.name === name);
  if (!found) throw new Error(`no capture named ${name}; run npm run assets`);
  return found;
};
export const place = (name: string, key: string): Place => {
  const found = shot(name).places[key];
  if (!found) throw new Error(`the capture ${name} has no ${key}; run npm run assets, or change the scene`);
  return found;
};
export const centre = (p: Place): Point => ({ x: p.x + p.w / 2, y: p.y + p.h / 2 });
export const at = (name: string, key: string) => centre(place(name, key));
export const WHOLE: Place = { x: 0, y: 0, w: VIEWPORT.width, h: VIEWPORT.height };
// The smallest rectangle around some places, with room around it.
export const around = (name: string, keys: string[], pad = 24): Place => {
  const ps = keys.map((k) => place(name, k));
  const x = Math.min(...ps.map((p) => p.x)) - pad, y = Math.min(...ps.map((p) => p.y)) - pad;
  return { x, y, w: Math.max(...ps.map((p) => p.x + p.w)) + pad - x, h: Math.max(...ps.map((p) => p.y + p.h)) + pad - y };
};

// A shot comes in at `at`: a quick cross-fade, or with `dive`, a zoom through the point
// that was clicked, as going into a package feels.
export type Shot = { at: number; name: string; fade?: number; dive?: Point };
// The camera starts toward `to` at `at` and frames it whole `ease` frames later.
export type Move = { at: number; to: Place; ease?: number };
// The mouse arrives at `to` at `at`, after `move` frames on the way, and clicks there if `click`.
export type Mouse = { at: number; to: Point; click?: boolean; move?: number };
// A key pressed at `at`, shown beside `to` for a moment.
export type Key = { at: number; label: string; to: Point };

const mix = (a: number, b: number, t: number) => a + (b - a) * t;
const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v));

function focusAt(frame: number, moves: Move[]): Place {
  let now = moves[0].to;
  for (const m of moves) {
    if (frame < m.at) break;
    const t = ramp(frame, m.at, m.at + (m.ease ?? 20));
    now = { x: mix(now.x, m.to.x, t), y: mix(now.y, m.to.y, t), w: mix(now.w, m.to.w, t), h: mix(now.h, m.to.h, t) };
  }
  return now;
}

// Fit the focus inside the screen, never showing past the capture's edges.
function camera(focus: Place, screen: { w: number; h: number }) {
  const k = Math.min(screen.w / focus.w, screen.h / focus.h);
  const vw = screen.w / k, vh = screen.h / k;
  const cx = vw >= VIEWPORT.width ? VIEWPORT.width / 2 : clamp(focus.x + focus.w / 2, vw / 2, VIEWPORT.width - vw / 2);
  const cy = vh >= VIEWPORT.height ? VIEWPORT.height / 2 : clamp(focus.y + focus.h / 2, vh / 2, VIEWPORT.height - vh / 2);
  const x0 = cx - vw / 2, y0 = cy - vh / 2;
  return { k, x0, y0, place: (p: Point): Point => ({ x: (p.x - x0) * k, y: (p.y - y0) * k }) };
}

function mouseAt(frame: number, path: Mouse[], start: Point) {
  let from = start;
  for (const m of path) {
    const move = m.move ?? 22;
    if (frame < m.at - move) return from;
    const t = ramp(frame, m.at - move, m.at - 2);
    if (t < 1) return { x: mix(from.x, m.to.x, t), y: mix(from.y, m.to.y, t) };
    from = m.to;
  }
  return from;
}

// One capture; `clip` keeps only that part of it, cut before it is scaled.
const Layer = ({ name, opacity, scale = 1, origin, clip }: { name: string; opacity: number; scale?: number; origin?: Point; clip?: Place }) => (
  <Img src={staticFile(`ui/${name}.png`)} style={{
    position: "absolute", left: 0, top: 0, width: VIEWPORT.width, height: VIEWPORT.height, opacity,
    transform: `scale(${scale})`, transformOrigin: origin ? `${origin.x}px ${origin.y}px` : "50% 50%",
    clipPath: clip ? `inset(${clip.y}px ${VIEWPORT.width - clip.x - clip.w}px ${VIEWPORT.height - clip.y - clip.h}px ${clip.x}px)` : undefined,
  }} />
);

// Going into a package: only the graph zooms through the clicked box, while the header
// and the files beside it cross-fade in place, as they do in the viewer.
const Dive = ({ from, to, t, origin }: { from: string; to: string; t: number; origin: Point }) => {
  const stage = place(to, "stage");
  return (
    <div style={{ position: "absolute", left: stage.x, top: stage.y, width: stage.w, height: stage.h, overflow: "hidden", background: colour.page }}>
      <div style={{ position: "absolute", left: -stage.x, top: -stage.y, width: VIEWPORT.width, height: VIEWPORT.height }}>
        <Layer name={from} opacity={1 - t} scale={1 + 0.4 * t} origin={origin} clip={place(from, "stage")} />
        <Layer name={to} opacity={t} scale={0.85 + 0.15 * t} origin={origin} clip={stage} />
      </div>
    </div>
  );
};

export const Screen = ({ shots, moves, mouse, keys = [], start, size }: {
  shots: Shot[];
  moves: Move[];
  mouse: Mouse[];
  keys?: Key[];
  start: Point;
  size: { w: number; h: number };
}) => {
  const frame = useCurrentFrame();
  const cam = camera(focusAt(frame, moves), size);
  let i = 0;
  shots.forEach((s, j) => { if (s.at <= frame) i = j; });
  const now = shots[i], before = shots[i - 1];
  const t = before ? ramp(frame, now.at, now.at + (now.fade ?? (now.dive ? 12 : 6))) : 1;
  const pointer = cam.place(mouseAt(frame, mouse, start));
  const shown = frame >= mouse[0].at - (mouse[0].move ?? 22) - 8;
  const clicks = mouse.filter((m) => m.click && frame >= m.at - 3 && frame < m.at + 16);
  const press = clicks.reduce((p, m) => Math.max(p, ramp(frame, m.at - 3, m.at) * (1 - ramp(frame, m.at + 2, m.at + 6))), 0);
  return (
    <div style={{ position: "absolute", inset: 0, overflow: "hidden" }}>
      <div style={{ position: "absolute", left: 0, top: 0, width: VIEWPORT.width, height: VIEWPORT.height, transformOrigin: "0 0",
        transform: `scale(${cam.k}) translate(${-cam.x0}px, ${-cam.y0}px)` }}>
        {before && t < 1 ? <Layer name={before.name} opacity={1} /> : null}
        <Layer name={now.name} opacity={t} />
        {before && t < 1 && now.dive ? <Dive from={before.name} to={now.name} t={t} origin={now.dive} /> : null}
      </div>
      {clicks.filter((m) => frame >= m.at).map((m) => <Ripple key={m.at} at={cam.place(m.to)} t={ramp(frame, m.at, m.at + 14)} />)}
      {keys.filter((k) => frame >= k.at - 4 && frame < k.at + 24).map((k) => (
        <Keycap key={k.at} at={cam.place(k.to)} label={k.label}
          opacity={ramp(frame, k.at - 4, k.at) * (1 - ramp(frame, k.at + 16, k.at + 24))}
          press={ramp(frame, k.at - 1, k.at + 1) * (1 - ramp(frame, k.at + 4, k.at + 7))} />
      ))}
      {shown ? <Pointer at={pointer} press={press} size={48} /> : null}
    </div>
  );
};
