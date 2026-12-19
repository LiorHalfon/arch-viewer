import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { frame as place, Graph } from "../components/Graph";
import { Caption } from "../components/Caption";
import { Pointer, Ripple } from "../components/Pointer";
import { views } from "../generated/archview";
import { ramp } from "../motion";
import { appLayout, colour, mono, type Rect, sans } from "../theme";
import { FADE, lengthOf } from "../timeline";

const CLICK = 34;
const CHECKOUT = "shop.orders.checkout";
const TEXT = 34; // the sentence's size: 44 characters to a line in every format
const LINES = 5;

// A selection in an agent's browser hands over the line's own sentence (card 1, ADR 0023).
// Its why runs to three sentences (ADR 0031), more than the scene has time to type: the
// panel keeps the last, what the import ties the line's start to, and the Check scene
// before it shows the whole why.
const shortened = (label: string) => {
  const [head, why] = label.split(" Why: ");
  if (!why) return label;
  const sentences = why.split(/(?<=[.!?]) /);
  return sentences.length > 1 ? `${head} Why: … ${sentences[sentences.length - 1]}` : label;
};
export const Select = () => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();
  const l = appLayout(width, height);
  const w = l.window;
  const drawing = views[CHECKOUT];
  const line = drawing.lines.find((e) => e.label.includes("breaks a rule"));
  if (!line) throw new Error("the checkout view has no broken rule to select");
  // Where the viewer scene's window was: the panel is sized to hold the sentence shown,
  // and the graph keeps clear of it, beside it in wide and above it in tall.
  const box = 24 + 44 + 10 + LINES * TEXT * 1.4 + 24 + 6;
  const panel = l.wide
    ? { left: w.x, top: w.y + (w.h - box) / 2, width: 980 }
    : { left: w.x, width: w.w, top: w.y + w.h - box };
  const graph: Rect = l.wide
    ? { x: w.x + 1020, y: w.y, w: w.w - 1020, h: w.h }
    : { x: w.x, y: w.y, w: w.w, h: w.h - box - 40 };
  const at = place(drawing, graph).place({ x: line.x, y: line.y });
  const start = { x: graph.x + graph.w * 0.95, y: graph.y + graph.h * 0.95 };
  const go = ramp(frame, 4, CLICK - 4);
  const pointer = { x: interpolate(go, [0, 1], [start.x, at.x]), y: interpolate(go, [0, 1], [start.y, at.y]) };
  const press = ramp(frame, CLICK - 3, CLICK) * (1 - ramp(frame, CLICK + 2, CLICK + 6));
  const picked = ramp(frame, CLICK, CLICK + 6);
  const said = shortened(line.label);
  const sentence = said.slice(0, Math.round(ramp(frame, CLICK + 8, CLICK + 72) * said.length));
  const css = `g.edge:not(.violation),g.node{opacity:${1 - 0.55 * picked}}`
    + `g.node[data-id="${line.source}"],g.node[data-id="${line.target}"]{opacity:1}`
    + `g.edge.violation path.line{stroke-width:${2 + 4 * picked}}`;
  return (
    <AbsoluteFill style={{ fontFamily: sans }}>
      <Caption lines={[{ at: FADE, headline: "Point at the problem", sub: "Select a line, and your agent gets the whole story", subAt: FADE + 8 }]} end={lengthOf("Select") - FADE} />
      <Graph id="select" drawing={drawing} area={graph} css={css} />
      <div style={{
        position: "absolute", ...panel, background: colour.card, border: `3px solid ${colour.green}`, borderRadius: 18,
        padding: "24px 28px", opacity: picked, transform: `translateY(${(1 - picked) * 20}px)`, boxShadow: "0 18px 40px rgba(15,20,25,.12)",
      }}>
        <div style={{ fontSize: 34, lineHeight: "44px", fontWeight: 600, color: colour.green, marginBottom: 10 }}>What your agent gets</div>
        <div style={{ fontFamily: mono, fontSize: TEXT, lineHeight: 1.4, color: colour.ink, height: LINES * TEXT * 1.4, overflowWrap: "break-word" }}>{sentence}</div>
      </div>
      {frame >= CLICK ? <Ripple at={at} t={ramp(frame, CLICK, CLICK + 14)} /> : null}
      <Pointer at={pointer} press={press} />
    </AbsoluteFill>
  );
};
