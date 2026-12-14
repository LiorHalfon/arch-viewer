import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { Caption, type Line } from "../components/Caption";
import { RulesFile } from "../components/RulesFile";
import { around, at, type Mouse, type Move, place, Screen, shot, type Shot, WHOLE } from "../components/Screen";
import type { Place } from "../generated/ui";
import { Window } from "../components/Window";
import { ramp } from "../motion";
import { appLayout, colour } from "../theme";

// The real viewer on the pizzeria, as scripts/capture.mjs drove it: into the kitchen and
// its stations, back up, Find, a file's source, a box's metrics, the graph coloured by
// zone and the metrics table. Then the rules file the check reads comes in over it.
// Frames count from the start of this scene; the music's bars fall about every 70
// frames, and the clicks land on them or on its beats.
const STATIONS = "pizzeria.kitchen.stations";
const boxes = (name: string) => Object.keys(shot(name).places).filter((k) => k.startsWith("box:"));
const WORD = "boxing";
const RULES = 562; // when the rules file comes in

const LINES: Line[] = [
  { at: 4, headline: "Visualize your architecture", sub: "High level components, or dive deeper into sub-components", subAt: 36 },
  { at: 172, headline: "Find your way around", sub: "Go back up, or search for any module" },
  { at: 278, headline: "From the map to the code", sub: "Click a file to read its source" },
  { at: 336, headline: "See where the risk is", sub: "Metrics for every component" },
  { at: 456, headline: "Find the code that's hard to change", sub: "Every component in one table, worst first" },
  { at: 556, headline: "Set the rules once", sub: "Which part may import which, in archview.toml" },
];

const SHOTS: Shot[] = [
  { at: 0, name: "top" },
  { at: 78, name: "kitchen", dive: at("top", "box:pizzeria.kitchen") },
  { at: 148, name: "stations", dive: at("kitchen", `box:${STATIONS}`) },
  { at: 217, name: "up", fade: 8 },
  { at: 232, name: "find0", fade: 3 },
  ...[...WORD].map((_, i) => ({ at: 238 + 4 * i, name: `find${i + 1}`, fade: 1 })),
  { at: 268, name: "found" },
  { at: 298, name: "source" },
  { at: 360, name: "card", fade: 4 },
  { at: 418, name: "menu", fade: 3 },
  { at: 434, name: "zone", fade: 5 },
  { at: 472, name: "metrics" },
];

const file = (name: string, id: string) => {
  const row = place(name, `file:${id}`);
  return { x: row.x + 60, y: row.y + row.h / 2 };  // on the file's name, not the row's middle
};

// The table's rows, top to bottom, as the viewer sorted them (by distance, worst first).
const rows = Object.keys(shot("metrics").places).filter((k) => k.startsWith("row:")).map((k) => k.slice(4))
  .sort((a, b) => place("metrics", `row:${a}`).y - place("metrics", `row:${b}`).y);
const row = (id: string) => { const r = place("metrics", `row:${id}`); return { x: r.x + 40, y: r.y + r.h / 2 }; };

const MOUSE: Mouse[] = [
  { at: 76, to: at("top", "box:pizzeria.kitchen"), click: true, move: 30 },
  { at: 146, to: at("kitchen", `box:${STATIONS}`), click: true, move: 28 },
  { at: 215, to: at("stations", "crumb:pizzeria"), click: true, move: 26 },
  { at: 296, to: file("found", `${STATIONS}.boxing`), click: true, move: 22 },
  { at: 356, to: at("source", `box:${STATIONS}.oven`), move: 22 },
  { at: 416, to: at("card", "view"), click: true, move: 18 },
  { at: 432, to: at("menu", "colour:zone"), click: true, move: 12 },
  { at: 470, to: at("zone", "metrics"), click: true, move: 14 },
  // Down the table, worst first, without clicking: a row's click opens that box instead.
  ...rows.map((id, i) => ({ at: 506 + 12 * i, to: row(id), move: i ? 10 : 20 })),
];

const card = around("card", ["card", `box:${STATIONS}.oven`], 30);
// The side panel from its title down to the bottom of `key`, so a push-in keeps the title.
const panel = (name: string, key: string): Place => {
  const p = place(name, "panel"), k = place(name, key);
  return { x: p.x, y: p.y, w: p.w, h: k.y + k.h + 16 - p.y };
};

// Wide frames show the whole window and lean in on what there is to read. The code gets
// a glance; the metrics get the time, the table most of it.
const WIDE: Move[] = [
  { at: 0, to: WHOLE },
  { at: 300, to: panel("source", "source"), ease: 16 },
  { at: 330, to: WHOLE, ease: 16 },
  { at: 360, to: card, ease: 18 },
  { at: 398, to: WHOLE, ease: 14 },
  { at: 436, to: around("zone", [...boxes("zone"), "colour:zone"], 30), ease: 18 },
  { at: 468, to: panel("metrics", "table"), ease: 18 },
  { at: 556, to: WHOLE, ease: 16 },
];

// Tall frames have room for part of the window, so the camera follows the mouse.
const TALL: Move[] = [
  { at: 0, to: around("top", boxes("top"), 30) },
  { at: 78, to: around("kitchen", boxes("kitchen"), 40) },
  { at: 148, to: around("stations", boxes("stations"), 40) },
  // One slow pan to the left, where the crumbs, Find and the file tree all sit, held until
  // the file is clicked: following Find's jump back to the stations is too much to watch.
  { at: 190, to: { x: 0, y: 0, w: 700, h: WHOLE.h }, ease: 26 },
  { at: 298, to: panel("source", "source"), ease: 18 },
  { at: 330, to: card, ease: 22 },
  { at: 398, to: around("menu", ["view", "colour:zone", "metrics"], 40), ease: 16 },
  { at: 436, to: around("zone", boxes("zone"), 30), ease: 14 },
  { at: 454, to: around("zone", ["colour:zone", "metrics"], 40), ease: 14 },
  { at: 470, to: panel("metrics", "table"), ease: 16 },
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
        <div style={{ position: "absolute", inset: 0, background: colour.page, opacity: 0.55 * ramp(frame, RULES, RULES + 12) }} />
      </Window>
      <RulesFile show={ramp(frame, RULES, RULES + 12)} mark={ramp(frame, RULES + 22, RULES + 30)} keyName="boxing" />
    </AbsoluteFill>
  );
};
