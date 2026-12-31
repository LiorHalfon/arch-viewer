import { Fragment } from "react";
import { rules } from "../generated/archkeep";
import { colour, mono } from "../theme";
import { INK } from "./RulesFile";
import { Window } from "./Window";

// Each component's reason to change, word for word from the rules file: [component, reason].
const REASONS = new Map([...rules.text.split("[archkeep.change_reason]")[1].matchAll(/^([\w.-]+) = "(.*)"$/gm)].map((m) => [m[1], m[2]]));

export const reasonOf = (name: string) => {
  const reason = REASONS.get(name);
  if (!reason) throw new Error(`${rules.path} gives no reason to change for ${name}`);
  return reason;
};

// A reason keeps one colour wherever it shows, so the eye can follow it from the rules
// file into the check's message.
export type Mark = { text: string; rgb: string; on: number };

export const Marked = ({ text, marks }: { text: string; marks: Mark[] }) => {
  for (const { text: reason, rgb, on } of marks) {
    const at = text.indexOf(reason);
    if (at < 0) continue;
    return <>
      <Marked text={text.slice(0, at)} marks={marks} />
      <span style={{ background: `rgba(${rgb}, ${on})`, borderRadius: 6, boxShadow: `0 0 0 4px rgba(${rgb}, ${on})`, boxDecorationBreak: "clone", WebkitBoxDecorationBreak: "clone" }}>{reason}</span>
      <Marked text={text.slice(at + reason.length)} marks={marks} />
    </>;
  }
  return <Fragment>{text}</Fragment>;
};

// The part of the rules file that holds the reasons of `names`, as an editor shows it.
export const ReasonsFile = ({ names, marks, width, bar, size }: { names: string[]; marks: Mark[]; width: number; bar: number; size: number }) => (
  <Window area={{ x: 0, y: 0, w: width, h: bar + 48 + (names.length + 1) * size * 1.7 }} bar={bar} address={rules.path} background={colour.card}>
    <div style={{ padding: "24px 28px", fontFamily: mono, fontSize: size, lineHeight: 1.7, color: INK.string, whiteSpace: "pre", textIndent: 0 }}>
      <div style={{ color: INK.section, fontWeight: 700 }}>[archkeep.change_reason]</div>
      {names.map((name) => (
        <div key={name}>
          <span style={{ color: INK.key }}>{name}</span><span style={{ color: colour.muted }}> = </span>"<Marked text={reasonOf(name)} marks={marks} />"
        </div>
      ))}
    </div>
  </Window>
);
