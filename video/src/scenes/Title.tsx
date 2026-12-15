import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { ramp } from "../motion";
import { colour, sans } from "../theme";

export const Title = () => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();
  const big = Math.min(width, height * 1.4) * 0.14;
  const a = ramp(frame, 0, 18);
  const b = ramp(frame, 12, 30);
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", fontFamily: sans, textAlign: "center", padding: 80 }}>
      <div style={{ fontSize: big, fontWeight: 700, color: colour.ink, letterSpacing: "-0.03em", opacity: a, transform: `translateY(${(1 - a) * 30}px)` }}>archview</div>
      <div style={{ fontSize: width > height ? 56 : 60, color: colour.muted, marginTop: 24, maxWidth: 1400, lineHeight: 1.25, opacity: b }}>
        Keep AI coding agents inside your architecture
      </div>
    </AbsoluteFill>
  );
};
