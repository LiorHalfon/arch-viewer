import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { frame as place, Graph } from "../components/Graph";
import { Pointer } from "../components/Pointer";
import { Words } from "../components/Words";
import { views } from "../generated/archview";
import { ramp } from "../motion";
import { colour, layout, mono, sans } from "../theme";
import { STATIONS } from "./Stations";

const CLICK = 45;

// A selection in Claude's browser hands over the line's own sentence (card 1, ADR 0023).
export const Select = () => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();
  const l = layout(width, height);
  const drawing = views[STATIONS];
  const line = drawing.lines.find((e) => e.label.includes("breaks a rule"));
  if (!line) throw new Error("the stations view has no broken rule to select");
  const at = place(drawing, l.graph).place({ x: line.x, y: line.y });
  const start = { x: l.graph.x + l.graph.w * 0.95, y: l.graph.y + l.graph.h * 0.95 };
  const go = ramp(frame, 8, CLICK - 4);
  const pointer = { x: interpolate(go, [0, 1], [start.x, at.x]), y: interpolate(go, [0, 1], [start.y, at.y]) };
  const press = ramp(frame, CLICK - 3, CLICK) * (1 - ramp(frame, CLICK + 2, CLICK + 6));
  const picked = ramp(frame, CLICK, CLICK + 6);
  const sentence = line.label.slice(0, Math.round(ramp(frame, CLICK + 10, CLICK + 70) * line.label.length));
  const css = `g.edge:not(.violation),g.node{opacity:${1 - 0.55 * picked}}`
    + `g.node[data-id="${line.source}"],g.node[data-id="${line.target}"]{opacity:1}`
    + `g.edge.violation path.line{stroke-width:${2 + 4 * picked}}`;
  const panel = l.wide
    ? { left: l.pad, top: 600, width: l.words.w }
    : { left: l.pad, right: l.pad, top: height - (height > 1600 ? 340 : 330) };
  return (
    <AbsoluteFill style={{ fontFamily: sans }}>
      <Words headline="Select a line in Claude's browser." sub="Claude gets the whole story, so you can just say: this shouldn't exist." from={0} />
      <Graph id="select" drawing={drawing} area={l.graph} css={css} />
      <div style={{
        position: "absolute", ...panel, background: colour.card, border: `3px solid ${colour.green}`, borderRadius: 18,
        padding: "24px 28px", opacity: picked, transform: `translateY(${(1 - picked) * 20}px)`, boxShadow: "0 18px 40px rgba(15,20,25,.12)",
      }}>
        <div style={{ fontSize: 34, fontWeight: 600, color: colour.green, marginBottom: 10 }}>What Claude gets</div>
        <div style={{ fontFamily: mono, fontSize: l.wide ? 36 : 34, lineHeight: 1.4, color: colour.ink, minHeight: l.wide ? 230 : 170 }}>{sentence}</div>
      </div>
      <Pointer at={pointer} press={press} />
    </AbsoluteFill>
  );
};
