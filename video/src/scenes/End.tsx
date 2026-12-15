import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { ramp } from "../motion";
import { colour, sans } from "../theme";

export const End = () => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();
  const wide = width > height;
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", fontFamily: sans, textAlign: "center", gap: 36, padding: 72 }}>
      <div style={{ fontSize: wide ? 120 : 130, fontWeight: 700, color: colour.ink, letterSpacing: "-0.03em", opacity: ramp(frame, 0, 15) }}>archview</div>
      <div style={{ fontSize: wide ? 52 : 50, color: colour.ink, opacity: ramp(frame, 10, 25) }}>
        Try the live demo, nothing to install
      </div>
      <div style={{ fontSize: wide ? 56 : 48, fontWeight: 700, color: colour.blue, opacity: ramp(frame, 18, 32) }}>
        liorhalfon.github.io/arch-viewer
      </div>
      <div style={{ fontSize: wide ? 40 : 42, color: colour.muted, opacity: ramp(frame, 26, 40), lineHeight: 1.4 }}>
        Python and TypeScript · open source, MIT
      </div>
    </AbsoluteFill>
  );
};
