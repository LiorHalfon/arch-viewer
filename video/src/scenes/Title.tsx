import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { Logo } from "../components/Logo";
import { ramp } from "../motion";
import { colour, sans } from "../theme";

export const Title = () => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();
  const big = Math.min(width, height * 1.4) * 0.78;
  const a = ramp(frame, 0, 18);
  const b = ramp(frame, 12, 30);
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", fontFamily: sans, textAlign: "center", padding: 80 }}>
      <div style={{ opacity: a, transform: `translateY(${(1 - a) * 30}px)` }}><Logo width={big} /></div>
      <div style={{ fontSize: width > height ? 56 : 60, color: colour.muted, marginTop: 48, maxWidth: 1400, lineHeight: 1.25, opacity: b }}>
        Keep AI coding agents inside your architecture
      </div>
    </AbsoluteFill>
  );
};
