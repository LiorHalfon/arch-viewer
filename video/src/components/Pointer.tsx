import { colour, mono } from "../theme";
import type { Point } from "./Graph";

// The arrow that stands in for the mouse; `press` shrinks it a little on a click.
export const Pointer = ({ at, press = 0, size = 64 }: { at: Point; press?: number; size?: number }) => (
  <svg
    width={size} height={size} viewBox="0 0 22 22"
    style={{ position: "absolute", left: at.x - size * 0.14, top: at.y - size * 0.09, transform: `scale(${1 - 0.18 * press})`, transformOrigin: "14% 9%", filter: "drop-shadow(0 4px 6px rgba(0,0,0,.25))" }}
  >
    <path d="M3 2 L3 18 L7.5 14 L10.5 20.5 L13 19.3 L10 13 L16 13 Z" fill="#1f2328" stroke="#fff" strokeWidth={1.5} strokeLinejoin="round" />
  </svg>
);

// The ring a click leaves; `t` runs from 0 to 1 over the frames after the click.
export const Ripple = ({ at, t }: { at: Point; t: number }) => (
  <div style={{
    position: "absolute", left: at.x - 10 - 34 * t, top: at.y - 10 - 34 * t, width: 20 + 68 * t, height: 20 + 68 * t,
    borderRadius: "50%", border: `4px solid ${colour.blue}`, opacity: 0.7 * (1 - t),
  }} />
);

// A key pressed on the keyboard, for what the viewer does without the mouse; `press`
// pushes it down.
export const Keycap = ({ at, label, opacity, press }: { at: Point; label: string; opacity: number; press: number }) => (
  <div style={{
    position: "absolute", left: at.x, top: at.y - 30, minWidth: 60, height: 60, padding: "0 16px", boxSizing: "border-box",
    display: "flex", alignItems: "center", justifyContent: "center", fontFamily: mono, fontSize: 30, fontWeight: 700,
    color: colour.ink, background: colour.card, border: `2px solid ${colour.muted}`, borderRadius: 12, opacity,
    boxShadow: `0 ${6 - 4 * press}px 0 ${colour.muted}`, transform: `translateY(${4 * press}px)`,
  }}>{label}</div>
);
