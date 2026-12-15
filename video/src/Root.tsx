import { Composition } from "remotion";
import { Demo } from "./Demo";
import { FPS } from "./theme";
import { DURATION } from "./timeline";

// One video, three frames: the README, YouTube and Show HN take the wide one, the
// LinkedIn and Reddit feeds the 4:5 one, stories the 9:16 one.
export const FORMATS = [
  { id: "Wide", width: 1920, height: 1080 },
  { id: "Feed", width: 1080, height: 1350 },
  { id: "Story", width: 1080, height: 1920 },
] as const;

export const Root = () => (
  <>
    {FORMATS.map((f) => (
      <Composition key={f.id} id={f.id} component={Demo} durationInFrames={DURATION} fps={FPS} width={f.width} height={f.height} />
    ))}
  </>
);
