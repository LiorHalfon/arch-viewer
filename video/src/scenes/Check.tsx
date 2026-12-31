import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { check } from "../generated/archkeep";
import { ramp } from "../motion";
import { Caption, type Line } from "../components/Caption";
import { type Mark, Marked, reasonOf, ReasonsFile } from "../components/Reasons";
import { appLayout, colour, mono, sans } from "../theme";
import { FADE, lengthOf } from "../timeline";

const COMMAND = "archkeep check";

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
const Columns = ({ line, perLine, marks }: { line: string; perLine: number; marks: Mark[] }) => (
  <>
    {line.split(/( {2,})/).map((part, i) =>
      part.trim() ? <span key={i} style={{ whiteSpace: part.length <= perLine ? "nowrap" : "normal" }}><Marked text={part} marks={marks} /></span> : part)}
  </>
);

// Once the message is in, the scene explains it a part at a time: the lines it is about
// stay bright and the rest dims, and the caption says what they mean. Each step starts on
// one of the music's beats.
type Step = Line & { from: number; to: number };
const STEPS: Step[] = [
  { at: 75, from: 1, to: whyFrom, headline: "The import that broke the rule", sub: "The file, the line, and the rule it breaks" },
  { at: 145, from: whyFrom, to: whyFrom + 2, headline: "Why the rule is there", sub: "Your reason for each part to change, from archkeep.toml" },
  { at: 302, from: whyFrom + 2, to: hintAt, headline: "What this import can cause", sub: "A change to how customers pick items can now reach the receipt" },
  { at: 406, from: hintAt, to: hintAt + 1, headline: "And how to fix it", sub: "So your agent knows what to do next" },
];
const [, REASONS, RISK, FIX] = STEPS;

// How brightly line `i` shows, and how much of the highlight is behind it.
const light = (frame: number, i: number) => {
  let bright = 1, lit = 0;
  for (const s of STEPS) {
    const t = ramp(frame, s.at, s.at + 10), on = i >= s.from && i < s.to;
    bright += ((on ? 1 : 0.28) - bright) * t;
    lit += ((on ? 1 : 0) - lit) * t;
  }
  return { bright, lit };
};

export const Check = () => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();
  const l = appLayout(width, height);
  const size = l.wide ? 34 : 30;
  const pad = l.wide ? 48 : 28;
  const perLine = Math.floor((l.window.w - 2 * pad) / (size * 0.6)); // the font's characters are 0.6 em wide
  const typed = COMMAND.slice(0, Math.round(ramp(frame, 6, 22) * COMMAND.length));
  const file = ramp(frame, REASONS.at + 24, REASONS.at + 36) * (1 - ramp(frame, RISK.at - 6, RISK.at + 4)); // the rules file, in and out
  const mark = (from: number) => ramp(frame, from, from + 12) * (1 - ramp(frame, FIX.at, FIX.at + 10));
  // Receipt's reason lights first, then cart's, which stays lit into what the import can cause.
  const marks = (strength: number): Mark[] => [
    { text: reasonOf("receipt"), rgb: "170, 110, 255", on: strength * mark(REASONS.at + 46) },
    { text: reasonOf("cart"), rgb: "255, 160, 40", on: strength * mark(REASONS.at + 82) },
  ];
  return (
    <AbsoluteFill style={{ fontFamily: sans }}>
      <Caption lines={[{ at: FADE, headline: "Agents won't break your rules", sub: "A deterministic check your agents run", subAt: FADE + 8 }, ...STEPS]} end={lengthOf("Check") - FADE} />
      <div style={{
        position: "absolute", left: l.window.x, width: l.window.w, top: l.window.y, boxSizing: "border-box", background: colour.terminal, borderRadius: 20,
        padding: `${l.wide ? 40 : 32}px ${pad}px`, fontFamily: mono, fontSize: size, lineHeight: 1.5, color: colour.terminalInk,
        whiteSpace: "pre-wrap", wordBreak: "break-word", opacity: ramp(frame, 4, 14), boxShadow: "0 24px 60px rgba(15,20,25,.25)",
      }}>
        <div><span style={{ color: "#4fd19b" }}>$ </span>{typed}<span style={{ opacity: frame % 30 < 15 && frame < 28 ? 1 : 0 }}>▍</span></div>
        {output.map((line, i) => {
          const { bright, lit } = light(frame, i);
          const glow = `rgba(255, 255, 255, ${0.09 * lit})`;
          return (
            <div key={i} style={{ position: "relative", zIndex: i === whyFrom + 1 ? 1 : 0 }}>
              <div style={{
                color: tone(line, i), opacity: bright * ramp(frame, 26 + i * 5, 32 + i * 5), paddingLeft: `${indent(line, i)}ch`, textIndent: i === whyFrom ? "-5ch" : 0,
                background: glow, boxShadow: `-${pad / 2}px 0 ${glow}, ${pad / 2}px 0 ${glow}`,
              }}>
                <Columns line={line.trim()} perLine={perLine - indent(line, i)} marks={marks(0.42)} />
              </div>
              {i === whyFrom + 1 && file > 0 ? (
                <div style={{ position: "absolute", left: 0, top: "100%", marginTop: 8, opacity: file, transform: `translateY(${(1 - file) * 30}px)` }}>
                  <ReasonsFile names={["receipt", "cart"]} marks={marks(0.38)} width={l.wide ? 1180 : l.window.w - 2 * pad} bar={l.bar} size={l.wide ? 34 : 28} />
                </div>
              ) : null}
            </div>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};
