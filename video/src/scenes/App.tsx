import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { Caption, type Line } from "../components/Caption";
import { around, at, type Mouse, type Move, place, Screen, shot, type Shot, WHOLE } from "../components/Screen";
import type { Place } from "../generated/ui";
import { Window } from "../components/Window";
import { appLayout } from "../theme";

// The real viewer on the pizzeria, as scripts/capture.mjs drove it: into the kitchen and
// its stations, back up, Find, a file's source, a box's metrics, the metrics table and
// the rule problems. Frames count from the start of this scene; the music's bars fall
// about every 70 frames, and the clicks land on them or on its beats.
const STATIONS = "pizzeria.kitchen.stations";
const boxes = (name: string) => Object.keys(shot(name).places).filter((k) => k.startsWith("box:"));
const WORD = "boxing";

const LINES: Line[] = [
  { at: 4, headline: "Visualize your architecture", sub: "High level components, or dive deeper into sub-components", subAt: 36 },
  { at: 172, headline: "Find your way around", sub: "Go back up, or search for any module" },
  { at: 283, headline: "From the map to the code", sub: "Click a file to read its source" },
  { at: 404, headline: "See where the risk is", sub: "Metrics for every component" },
  { at: 548, headline: "Catch cycles and broken rules", sub: "Set the rules once, see every break" },
];

const SHOTS: Shot[] = [
  { at: 0, name: "top" },
  { at: 78, name: "kitchen", dive: at("top", "box:pizzeria.kitchen") },
  { at: 148, name: "stations", dive: at("kitchen", `box:${STATIONS}`) },
  { at: 217, name: "up", fade: 8 },
  { at: 232, name: "find0", fade: 3 },
  ...[...WORD].map((_, i) => ({ at: 238 + 4 * i, name: `find${i + 1}`, fade: 1 })),
  { at: 268, name: "found" },
  { at: 302, name: "source" },
  { at: 436, name: "card", fade: 4 },
  { at: 478, name: "menu", fade: 3 },
  { at: 502, name: "metrics" },
  { at: 566, name: "rules" },
];

const file = (name: string, id: string) => {
  const row = place(name, `file:${id}`);
  return { x: row.x + 60, y: row.y + row.h / 2 };  // on the file's name, not the row's middle
};

const MOUSE: Mouse[] = [
  { at: 76, to: at("top", "box:pizzeria.kitchen"), click: true, move: 30 },
  { at: 146, to: at("kitchen", `box:${STATIONS}`), click: true, move: 28 },
  { at: 215, to: at("stations", "crumb:pizzeria"), click: true, move: 26 },
  { at: 300, to: file("found", `${STATIONS}.boxing`), click: true, move: 24 },
  { at: 432, to: at("source", `box:${STATIONS}.oven`), move: 26 },
  { at: 476, to: at("card", "view"), click: true, move: 24 },
  { at: 500, to: at("menu", "metrics"), click: true, move: 16 },
  { at: 564, to: at("metrics", "rules"), click: true, move: 26 },
];

const oven = place("rules", `box:${STATIONS}.oven`);
const card = around("card", ["card", `box:${STATIONS}.oven`], 30);
// The side panel from its title down to the bottom of `key`, so a push-in keeps the title.
const panel = (name: string, key: string): Place => {
  const p = place(name, "panel"), k = place(name, key);
  return { x: p.x, y: p.y, w: p.w, h: k.y + k.h + 16 - p.y };
};

// Wide frames show the whole window and lean in on what there is to read.
const WIDE: Move[] = [
  { at: 0, to: WHOLE },
  { at: 306, to: panel("source", "source"), ease: 22 },
  { at: 384, to: WHOLE, ease: 18 },
  { at: 438, to: card },
  { at: 462, to: WHOLE, ease: 14 },
  { at: 506, to: panel("metrics", "table") },
  { at: 546, to: WHOLE, ease: 16 },
  { at: 572, to: { x: oven.x - 30, y: 40, w: WHOLE.w - oven.x + 30, h: 470 }, ease: 24 },
];

// Tall frames have room for part of the window, so the camera follows the mouse.
const TALL: Move[] = [
  { at: 0, to: around("top", boxes("top"), 30) },
  { at: 78, to: around("kitchen", boxes("kitchen"), 40) },
  { at: 148, to: around("stations", boxes("stations"), 40) },
  { at: 186, to: { x: 0, y: 0, w: 700, h: WHOLE.h } },
  { at: 268, to: around("found", boxes("found"), 30), ease: 12 },
  { at: 280, to: { x: 0, y: 0, w: 700, h: WHOLE.h }, ease: 18 },
  { at: 302, to: panel("source", "source") },
  { at: 404, to: card, ease: 24 },
  { at: 452, to: around("menu", ["view", "metrics"], 40) },
  { at: 502, to: panel("metrics", "table") },
  { at: 540, to: { x: WHOLE.w - 560, y: 0, w: 560, h: 560 }, ease: 22 },
];

export const App = () => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();
  const l = appLayout(width, height);
  let now = SHOTS[0];
  for (const s of SHOTS) if (s.at <= frame) now = s;
  return (
    <AbsoluteFill>
      <Caption lines={LINES} />
      <Window area={l.window} bar={l.bar} address={`127.0.0.1:8765/${shot(now.name).hash}`}>
        <Screen shots={SHOTS} moves={l.wide ? WIDE : TALL} mouse={MOUSE} start={{ x: WHOLE.w - 200, y: WHOLE.h - 40 }} size={l.screen} />
      </Window>
    </AbsoluteFill>
  );
};
