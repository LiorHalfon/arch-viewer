import type { ReactNode } from "react";
import { Audio } from "@remotion/media";
import { linearTiming, TransitionSeries } from "@remotion/transitions";
import { fade } from "@remotion/transitions/fade";
import { AbsoluteFill, interpolate, staticFile, useCurrentFrame } from "remotion";
import { App } from "./scenes/App";
import { Check } from "./scenes/Check";
import { End } from "./scenes/End";
import { Select } from "./scenes/Select";
import { Title } from "./scenes/Title";
import { colour } from "./theme";
import { DURATION, FADE, SCENES, type SceneName } from "./timeline";

// What each scene shows; its length lives in timeline.ts.
const RENDER: Record<SceneName, () => ReactNode> = {
  Title: () => <Title />,
  App: () => <App />,
  Check: () => <Check />,
  Select: () => <Select />,
  End: () => <End />,
};

// The music ends on its own fade; the last half second only makes sure of it.
export const Demo = () => {
  const frame = useCurrentFrame();
  return (
  <AbsoluteFill style={{ background: colour.page }}>
    <Audio src={staticFile("music/glossy-funk-pocket.m4a")}
      volume={interpolate(frame, [DURATION - 15, DURATION], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })} />
    <TransitionSeries>
      {SCENES.flatMap((s, i) => [
        ...(i ? [<TransitionSeries.Transition key={`t${i}`} presentation={fade()} timing={linearTiming({ durationInFrames: FADE })} />] : []),
        <TransitionSeries.Sequence key={s.name} name={s.name} durationInFrames={s.length}>
          <AbsoluteFill style={{ background: colour.page }}>{RENDER[s.name]()}</AbsoluteFill>
        </TransitionSeries.Sequence>,
      ])}
    </TransitionSeries>
  </AbsoluteFill>
  );
};
