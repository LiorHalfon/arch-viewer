import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { Graph } from "../components/Graph";
import { Words } from "../components/Words";
import { views } from "../generated/archview";
import { pulse, ramp, reveal } from "../motion";
import { layout } from "../theme";

export const STATIONS = "pizzeria.kitchen.stations";

// The kitchen's stations: first the cycle, then the broken rule.
export const Stations = ({ ruleAt }: { ruleAt: number }) => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();
  const l = layout(width, height);
  const drawing = views[STATIONS];
  const order = Object.entries(drawing.boxes).sort(([, a], [, b]) => a.y - b.y).map(([id]) => id);
  const onCycle = ramp(frame, 24, 36) * (1 - ramp(frame, ruleAt - 6, ruleAt + 6));
  const onRule = ramp(frame, ruleAt, ruleAt + 12);
  const dim = Math.max(onCycle, onRule);
  const css = reveal(order, frame, 0, 3)
    + `g.edge:not(.cycle):not(.violation){opacity:${1 - 0.7 * dim}}`
    + `g.node:not(.cycle){opacity:${1 - 0.5 * onCycle}}`
    + `g.edge.cycle path.line{stroke-width:${2 + 4 * onCycle * pulse(frame)}}`
    + `g.edge.cycle{opacity:${1 - 0.7 * onRule}}`
    + `g.edge.violation path.line{stroke-width:${2 + 4 * onRule * pulse(frame)}}`
    + `g.edge.violation{opacity:${1 - 0.7 * onCycle}}`;
  return (
    <AbsoluteFill>
      <Words headline="Cycles show in red." sub="oven and toppings import each other." from={20} until={ruleAt} />
      <Words headline="Broken rules show dashed." sub="Your rules say boxing may import only oven. Here it imports dough." from={ruleAt + 4} />
      <Graph id="stations" drawing={drawing} area={l.graph} css={css} />
    </AbsoluteFill>
  );
};
