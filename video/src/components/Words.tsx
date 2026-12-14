import { interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { colour, layout, sans } from "../theme";

// The headline and one line under it, sliding in at `from`.
export const Words = ({ headline, sub, from = 0, until, top = false }: { headline: string; sub?: string; from?: number; until?: number; top?: boolean }) => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();
  const l = layout(width, height);
  const fadeIn = interpolate(frame, [from, from + 12], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const fadeOut = until === undefined ? 1 : interpolate(frame, [until - 10, until], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const rise = interpolate(fadeIn, [0, 1], [24, 0]);
  return (
    <div style={{
      position: "absolute", left: l.words.x, top: l.words.y, width: l.words.w, height: l.words.h,
      display: "flex", flexDirection: "column", justifyContent: l.wide && !top ? "center" : "flex-start", gap: 28,
      opacity: fadeIn * fadeOut, transform: `translateY(${rise}px)`, fontFamily: sans,
    }}>
      <div style={{ fontSize: l.headline, fontWeight: 700, lineHeight: 1.1, color: colour.ink, letterSpacing: "-0.02em" }}>{headline}</div>
      {sub ? <div style={{ fontSize: l.sub, lineHeight: 1.35, color: colour.muted }}>{sub}</div> : null}
    </div>
  );
};
