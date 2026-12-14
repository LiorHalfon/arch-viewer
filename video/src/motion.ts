import { Easing, interpolate } from "remotion";

// 0 before frame a, 1 after frame b, eased in between.
export const ramp = (frame: number, a: number, b: number) =>
  interpolate(frame, [a, b], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.inOut(Easing.cubic) });
