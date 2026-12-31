import { Fragment } from "react";
import { useVideoConfig } from "remotion";
import { rules } from "../generated/archkeep";
import { appLayout, colour, mono, type Rect } from "../theme";
import { Window } from "./Window";

// The rules file the check reads, as an editor shows it, without its comments: the
// video says in its caption what the file is for.
// Its reasons to change are left out too: the Check scene shows them under the broken
// rule, where they matter.
const LINES = rules.text.split("[archkeep.change_reason]")[0].split("\n").filter((l) => !l.trim().startsWith("#"))
  .filter((l, i, all) => l.trim() || (i > 0 && all[i - 1].trim()))
  .join("\n").trim().split("\n");

export const INK = { section: "#8250df", key: "#0550ae", string: "#0a3069", literal: "#cf222e" };

function Toml({ line }: { line: string }) {
  if (/^\s*\[.*\]\s*$/.test(line)) return <span style={{ color: INK.section, fontWeight: 700 }}>{line}</span>;
  const m = /^(\s*[\w.-]+)(\s*=\s*)(.*)$/.exec(line);
  if (!m) return <>{line}</>;
  const value = m[3].split(/("[^"]*")/).map((part, i) =>
    part.startsWith('"') ? <span key={i} style={{ color: INK.string }}>{part}</span>
      : <Fragment key={i}>{part.split(/\b(true|false)\b/).map((p, j) =>
        p === "true" || p === "false" ? <span key={j} style={{ color: INK.literal }}>{p}</span> : p)}</Fragment>);
  return <><span style={{ color: INK.key }}>{m[1]}</span><span style={{ color: colour.muted }}>{m[2]}</span>{value}</>;
}

// `show` brings the window in (0..1); `mark` lights the rule for `key` (0..1).
export const RulesFile = ({ show, mark, keyName }: { show: number; mark: number; keyName: string }) => {
  const { width, height } = useVideoConfig();
  const l = appLayout(width, height);
  const size = l.wide ? 34 : 32;
  const h = 72 + l.bar + LINES.length * size * 1.6;
  const w = l.wide ? 1100 : l.window.w - 80;
  const area: Rect = { x: l.window.x + (l.window.w - w) / 2, y: l.window.y + Math.max(40, (l.window.h - h) / 2), w, h };
  return (
    <div style={{ position: "absolute", inset: 0, opacity: show, transform: `translateY(${(1 - show) * 40}px)` }}>
      <Window area={area} bar={l.bar} address={rules.path} background={colour.card}>
        <div style={{ padding: "36px 0", fontFamily: mono, fontSize: size, lineHeight: 1.6, color: colour.ink, whiteSpace: "pre" }}>
          {LINES.map((line, i) => {
            const lit = line.trim().startsWith(`${keyName} `) ? mark : 0;
            return (
              <div key={i} style={{ padding: "0 44px", background: `rgba(255, 220, 90, ${0.38 * lit})`, boxShadow: lit ? `inset 6px 0 rgba(198, 40, 40, ${lit})` : "none" }}>
                <Toml line={line} />{line ? "" : " "}
              </div>
            );
          })}
        </div>
      </Window>
    </div>
  );
};
