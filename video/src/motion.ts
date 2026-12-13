import { Easing, interpolate } from "remotion";

// 0 before frame a, 1 after frame b, eased in between.
export const ramp = (frame: number, a: number, b: number) =>
  interpolate(frame, [a, b], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.inOut(Easing.cubic) });

// A slow 0..1..0 swell, for drawing the eye to a line.
export const pulse = (frame: number, period = 30) => 0.5 - 0.5 * Math.cos((frame / period) * 2 * Math.PI);

// CSS that brings in boxes one after another from frame `start`, then the lines.
export function reveal(ids: string[], frame: number, start = 0, step = 5) {
  const boxes = ids.map((id, i) => `g.node[data-id="${id}"]{opacity:${ramp(frame, start + i * step, start + i * step + 12)}}`);
  const lines = `g.edge{opacity:${ramp(frame, start + ids.length * step, start + ids.length * step + 18)}}`;
  return boxes.join("") + lines;
}
