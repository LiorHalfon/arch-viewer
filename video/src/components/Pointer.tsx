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
