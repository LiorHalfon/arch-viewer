import { interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { appLayout, colour, sans } from "../theme";

export type Line = { at: number; headline: string; sub?: string; subAt?: number };

const fade = (frame: number, a: number, b: number) => interpolate(frame, [a, b], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

// The caption above the window: at `at` a line fades out, then the next fades in, so the
// two never overlap; its second line follows a beat later.
export const Caption = ({ lines }: { lines: Line[] }) => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();
  const l = appLayout(width, height);
  return (
    <>
      {lines.map((line, i) => {
        const next = lines[i + 1]?.at ?? Infinity;
        const start = i ? line.at + 6 : line.at;
        if (frame < start || frame >= next + 6) return null;
        const show = fade(frame, start, start + 8) * (next === Infinity ? 1 : 1 - fade(frame, next, next + 6));
        const subAt = line.subAt ?? line.at + 16;
        const sub = fade(frame, subAt, subAt + 10);
        return (
          <div key={line.headline} style={{
            position: "absolute", left: l.caption.x, top: l.caption.y, width: l.caption.w, height: l.caption.h, fontFamily: sans,
            display: "flex", flexDirection: "column", justifyContent: l.wide ? "flex-start" : "flex-end", gap: l.wide ? 12 : 18,
            opacity: show, transform: `translateY(${(1 - show) * 16}px)`,
          }}>
            <div style={{ fontSize: l.headline, fontWeight: 700, lineHeight: 1.1, color: colour.ink, letterSpacing: "-0.02em" }}>{line.headline}</div>
            {line.sub ? <div style={{ fontSize: l.sub, lineHeight: 1.3, color: colour.muted, opacity: sub, transform: `translateY(${(1 - sub) * 10}px)` }}>{line.sub}</div> : null}
          </div>
        );
      })}
    </>
  );
};
