import type { ReactNode } from "react";
import { Audio } from "@remotion/media";
import { linearTiming, type TransitionPresentation, type TransitionPresentationComponentProps, TransitionSeries } from "@remotion/transitions";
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

// A cut fades the old scene out to the page, then the new one in, so the two never show
// through each other.
const Dip = ({ children, presentationDirection, presentationProgress }: TransitionPresentationComponentProps<Record<string, never>>) => (
  <AbsoluteFill style={{ opacity: presentationDirection === "exiting" ? Math.max(0, 1 - 2 * presentationProgress) : Math.max(0, 2 * presentationProgress - 1) }}>
    {children}
  </AbsoluteFill>
);
const dip = (): TransitionPresentation<Record<string, never>> => ({ component: Dip, props: {} });

// The music ends on its own fade; the last half second only makes sure of it.
export const Demo = () => {
  const frame = useCurrentFrame();
  return (
  <AbsoluteFill style={{ background: colour.page }}>
    <Audio src={staticFile("music/glossy-funk-pocket.m4a")}
      volume={interpolate(frame, [DURATION - 15, DURATION], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })} />
    <TransitionSeries>
      {SCENES.flatMap((s, i) => [
        ...(i ? [<TransitionSeries.Transition key={`t${i}`} presentation={dip()} timing={linearTiming({ durationInFrames: FADE })} />] : []),
        <TransitionSeries.Sequence key={s.name} name={s.name} durationInFrames={s.length}>
          <AbsoluteFill style={{ background: colour.page }}>{RENDER[s.name]()}</AbsoluteFill>
        </TransitionSeries.Sequence>,
      ])}
    </TransitionSeries>
  </AbsoluteFill>
  );
};
