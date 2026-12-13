import type { ReactNode } from "react";
import { AbsoluteFill, interpolate, Sequence, useCurrentFrame } from "remotion";
import { Check } from "./scenes/Check";
import { Drill } from "./scenes/Drill";
import { End } from "./scenes/End";
import { Select } from "./scenes/Select";
import { STATIONS, Stations } from "./scenes/Stations";
import { Title } from "./scenes/Title";
import { colour } from "./theme";

const FADE = 12; // frames each scene takes to fade in and out; neighbours overlap by this

// Scene lengths in frames, at 30 per second.
const SCENES: { length: number; render: () => ReactNode }[] = [
  { length: 75, render: () => <Title /> },
  {
    length: 175,
    render: () => (
      <Drill root="pizzeria" into="pizzeria.kitchen" diveAt={125}
        headline="Your code's packages, in layers." sub="Arrows point from the importer to what it imports. Thicker means more imports." />
    ),
  },
  {
    length: 115,
    render: () => <Drill root="pizzeria.kitchen" into={STATIONS} diveAt={65} headline="Click one to go inside." sub="Here, the kitchen." />,
  },
  { length: 210, render: () => <Stations ruleAt={100} /> },
  { length: 200, render: () => <Check /> },
  { length: 185, render: () => <Select /> },
  { length: 120, render: () => <End /> },
];

const starts = SCENES.reduce<number[]>((acc, _, i) => [...acc, i ? acc[i - 1] + SCENES[i - 1].length - FADE : 0], []);
export const DURATION = starts[starts.length - 1] + SCENES[SCENES.length - 1].length;

const Fade = ({ length, children }: { length: number; children: ReactNode }) => {
  const frame = useCurrentFrame();
  const opacity = interpolate(frame, [0, FADE, length - FADE, length], [0, 1, 1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  return <AbsoluteFill style={{ opacity }}>{children}</AbsoluteFill>;
};

export const Demo = () => (
  <AbsoluteFill style={{ background: colour.page }}>
    {SCENES.map((s, i) => (
      <Sequence key={i} from={starts[i]} durationInFrames={s.length}>
        <Fade length={s.length}>{s.render()}</Fade>
      </Sequence>
    ))}
  </AbsoluteFill>
);
