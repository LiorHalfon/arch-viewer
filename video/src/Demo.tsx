import type { ReactNode } from "react";
import { linearTiming, TransitionSeries } from "@remotion/transitions";
import { fade } from "@remotion/transitions/fade";
import { AbsoluteFill } from "remotion";
import { Check } from "./scenes/Check";
import { Drill } from "./scenes/Drill";
import { End } from "./scenes/End";
import { Select } from "./scenes/Select";
import { STATIONS, Stations } from "./scenes/Stations";
import { Title } from "./scenes/Title";
import { colour } from "./theme";
import { FADE, SCENES, type SceneName } from "./timeline";

// What each scene shows; its length lives in timeline.ts.
const RENDER: Record<SceneName, () => ReactNode> = {
  Title: () => <Title />,
  Packages: () => (
    <Drill root="pizzeria" into="pizzeria.kitchen" diveAt={125}
      headline="Your code's packages, in layers." sub="Arrows point from the importer to what it imports. Thicker means more imports." />
  ),
  Kitchen: () => <Drill root="pizzeria.kitchen" into={STATIONS} diveAt={65} headline="Click one to go inside." sub="Here, the kitchen." />,
  Stations: () => <Stations ruleAt={100} />,
  Check: () => <Check />,
  Select: () => <Select />,
  End: () => <End />,
};

export const Demo = () => (
  <AbsoluteFill style={{ background: colour.page }}>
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
