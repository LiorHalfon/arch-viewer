import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { check } from "../generated/archview";
import { ramp } from "../motion";
import { colour, layout, mono, sans } from "../theme";

const COMMAND = "archview check";

// The rule violation from the real output, then its summary line. The cycle block is
// left out: the scene is about what an agent gets back.
const output = (() => {
  const lines = check.trimEnd().split("\n");
  const start = lines.findIndex((s) => s.includes("VIOLATION"));
  const end = lines.findIndex((s, i) => i > start && s.trim().startsWith("hint:"));
  return [lines[0], ...lines.slice(start, end + 1), lines[lines.length - 1]];
})();

const tone = (line: string) =>
  line.includes("VIOLATION") || line.includes("exit 1") ? colour.red : line.trim().startsWith("hint:") ? "#e8b04b" : colour.terminalInk;

export const Check = () => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();
  const l = layout(width, height);
  const typed = COMMAND.slice(0, Math.round(ramp(frame, 8, 30) * COMMAND.length));
  const top = l.wide ? 300 : l.words.y + l.words.h - 40;
  return (
    <AbsoluteFill style={{ fontFamily: sans }}>
      <div style={{ position: "absolute", left: l.pad, top: l.pad, right: l.pad, opacity: ramp(frame, 0, 12) }}>
        <div style={{ fontSize: l.headline, fontWeight: 700, color: colour.ink, letterSpacing: "-0.02em", lineHeight: 1.1 }}>
          archview check fails with the file and the line.
        </div>
        <div style={{ fontSize: l.sub, color: colour.muted, marginTop: 20, lineHeight: 1.35 }}>
          In Claude Code's Stop hook, the agent sees this before it can say it's done.
        </div>
      </div>
      <div style={{
        position: "absolute", left: l.pad, right: l.pad, top, background: colour.terminal, borderRadius: 20,
        padding: l.wide ? "40px 48px" : "36px 36px", fontFamily: mono, fontSize: l.code, lineHeight: 1.5, color: colour.terminalInk,
        whiteSpace: "pre-wrap", wordBreak: "break-word", opacity: ramp(frame, 4, 14), boxShadow: "0 24px 60px rgba(15,20,25,.25)",
      }}>
        <div><span style={{ color: "#4fd19b" }}>$ </span>{typed}<span style={{ opacity: frame % 30 < 15 && frame < 40 ? 1 : 0 }}>▍</span></div>
        {output.map((line, i) => (
          <div key={i} style={{ color: tone(line), opacity: ramp(frame, 40 + i * 7, 46 + i * 7), paddingLeft: line.startsWith("    ") ? "2ch" : 0 }}>
            {line.trim()}
          </div>
        ))}
      </div>
    </AbsoluteFill>
  );
};
