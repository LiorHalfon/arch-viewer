import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { check } from "../generated/archview";
import { ramp } from "../motion";
import { Caption } from "../components/Caption";
import { appLayout, colour, mono, sans } from "../theme";
import { FADE, lengthOf } from "../timeline";

const COMMAND = "archview check";

// The rule violation from the real output, with why it matters and the hint, then its
// summary line. The cycle block is left out: the scene is about what an agent gets back.
const output = (() => {
  const lines = check.trimEnd().split("\n");
  const start = lines.findIndex((s) => s.includes("VIOLATION"));
  const end = lines.findIndex((s, i) => i > start && s.trim().startsWith("hint:"));
  // "exit 1" stays on one line.
  return [lines[0], ...lines.slice(start, end + 1), lines[lines.length - 1].replace(/ exit (\d+)$/, " exit\u00a0$1")];
})();

const WHY = "#8ec9ff";
// The why's own lines, after its first: everything between "why:" and "hint:".
const whyFrom = output.findIndex((s) => s.trim().startsWith("why:"));
const hintAt = output.findIndex((s) => s.trim().startsWith("hint:"));
const inWhy = (i: number) => whyFrom >= 0 && i >= whyFrom && i < hintAt;

const tone = (line: string, i: number) =>
  line.includes("VIOLATION") || /exit\s1$/.test(line) ? colour.red
    : line.trim().startsWith("hint:") ? "#e8b04b" : inWhy(i) ? WHY : colour.terminalInk;
// Indented lines step in 2ch. A why's sentences line up after "why: ", its first one
// too when it wraps, so each of them starts 7ch in.
const indent = (line: string, i: number) => (inWhy(i) ? 7 : line.startsWith("    ") ? 2 : 0);

// A line of the output wraps only between its columns (two or more spaces) where a
// column fits on a line, so "2 problems" or a line of code never splits.
const Columns = ({ line, perLine }: { line: string; perLine: number }) => (
  <>
    {line.split(/( {2,})/).map((part, i) =>
      part.trim() ? <span key={i} style={{ whiteSpace: part.length <= perLine ? "nowrap" : "normal" }}>{part}</span> : part)}
  </>
);

export const Check = () => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();
  const l = appLayout(width, height);
  const size = l.wide ? 34 : 30;
  const pad = l.wide ? 48 : 28;
  const perLine = Math.floor((l.window.w - 2 * pad) / (size * 0.6)); // the font's characters are 0.6 em wide
  const typed = COMMAND.slice(0, Math.round(ramp(frame, 6, 22) * COMMAND.length));
  return (
    <AbsoluteFill style={{ fontFamily: sans }}>
      <Caption lines={[{ at: FADE, headline: "Agents won't break your rules", sub: "A deterministic check your agents run", subAt: FADE + 8 }]} end={lengthOf("Check") - FADE} />
      <div style={{
        position: "absolute", left: l.window.x, width: l.window.w, top: l.window.y, boxSizing: "border-box", background: colour.terminal, borderRadius: 20,
        padding: `${l.wide ? 40 : 32}px ${pad}px`, fontFamily: mono, fontSize: size, lineHeight: 1.5, color: colour.terminalInk,
        whiteSpace: "pre-wrap", wordBreak: "break-word", opacity: ramp(frame, 4, 14), boxShadow: "0 24px 60px rgba(15,20,25,.25)",
      }}>
        <div><span style={{ color: "#4fd19b" }}>$ </span>{typed}<span style={{ opacity: frame % 30 < 15 && frame < 28 ? 1 : 0 }}>▍</span></div>
        {output.map((line, i) => (
          <div key={i} style={{ color: tone(line, i), opacity: ramp(frame, 28 + i * 6, 34 + i * 6), paddingLeft: `${indent(line, i)}ch`, textIndent: i === whyFrom ? "-5ch" : 0 }}>
            <Columns line={line.trim()} perLine={perLine - indent(line, i)} />
          </div>
        ))}
      </div>
    </AbsoluteFill>
  );
};
