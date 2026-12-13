import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { Graph } from "../components/Graph";
import { Words } from "../components/Words";
import { views } from "../generated/archview";
import { ramp, reveal } from "../motion";
import { colour, layout } from "../theme";

// One view drawing itself, then the camera diving into the package `into`.
export const Drill = ({ root, into, headline, sub, diveAt }: {
  root: string;
  into: string;
  headline: string;
  sub: string;
  diveAt: number;
}) => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();
  const l = layout(width, height);
  const drawing = views[root];
  const order = Object.entries(drawing.boxes).sort(([, a], [, b]) => a.y - b.y || a.x - b.x).map(([id]) => id);
  const pick = ramp(frame, diveAt - 25, diveAt - 10);
  const css = reveal(order, frame, 4, 5)
    + `g.node[data-id="${into}"] rect.shape{stroke:${colour.blue};stroke-width:${2 + 3 * pick}}`
    + `g.node:not([data-id="${into}"]),g.edge{opacity:${1 - 0.75 * ramp(frame, diveAt, diveAt + 20)}}`;
  return (
    <AbsoluteFill>
      <Words headline={headline} sub={sub} from={6} />
      <Graph id={root.replace(/\./g, "-")} drawing={drawing} area={l.graph} css={css}
        camera={{ focus: drawing.boxes[into], zoom: 4, t: ramp(frame, diveAt, diveAt + 40) }} />
    </AbsoluteFill>
  );
};
