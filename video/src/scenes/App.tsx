import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { Caption, type Line } from "../components/Caption";
import { RulesFile } from "../components/RulesFile";
import { around, at, type Key, type Mouse, type Move, place, Screen, shot, type Shot, WHOLE } from "../components/Screen";
import type { Place } from "../generated/ui";
import { Window } from "../components/Window";
import { ramp } from "../motion";
import { appLayout, colour } from "../theme";
import { FADE, lengthOf } from "../timeline";

// The real viewer on the shop, as scripts/capture.mjs drove it: into the business rules
// and their checkout, back up, Find, a file's source, a box's metrics, the graph coloured by
// zone and the metrics table. Then the rules file the check reads comes in over it.
// Frames count from the start of this scene; the music's bars fall about every 70
// frames, and the clicks land on them or on its beats.
const CHECKOUT = "shop.orders.checkout";
const boxes = (name: string) => Object.keys(shot(name).places).filter((k) => k.startsWith("box:"));
const WORD = "receipt";
const RULES = 562; // when the rules file comes in

const LINES: Line[] = [
  { at: 12, headline: "Visualize your architecture", sub: "High-level components, or dive deeper into sub-components", subAt: 40 },
  { at: 172, headline: "Find your way around", sub: "Go back up, or search for any module" },
  { at: 278, headline: "From the map to the code", sub: "Click a file to read its source" },
  { at: 352, headline: "See where the risk is", sub: "Metrics for every component" },
  { at: 456, headline: "Find the code that's hard to change", sub: "Every component in one table, worst first" },
  { at: 556, headline: "Set the rules once", sub: "Which part may import which, in archview.toml" },
];

// The viewer changes at once on a click, so most shots cut in a few frames: a longer
// cross-fade shows both screens at once.
const SHOTS: Shot[] = [
  { at: 0, name: "top" },
  { at: 78, name: "orders", dive: at("top", "box:shop.orders") },
  { at: 148, name: "checkout", dive: at("orders", `box:${CHECKOUT}`) },
  { at: 217, name: "up", fade: 8 },
  { at: 232, name: "find0", fade: 3 },
  // The letters take 15 frames whatever the word, so it is whole a few frames before Enter.
  ...[...WORD].map((_, i) => ({ at: 236 + Math.round((15 * i) / (WORD.length - 1)), name: `find${i + 1}`, fade: 1 })),
  { at: 258, name: "found", fade: 4 },
  { at: 308, name: "source", fade: 1 },
  { at: 378, name: "card", fade: 4 },
  { at: 426, name: "menu", fade: 2 },
  { at: 442, name: "zone", fade: 3 },
  { at: 472, name: "metrics", fade: 1 },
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
  { at: 76, to: at("top", "box:shop.orders"), click: true, move: 30 },
  { at: 146, to: at("orders", `box:${CHECKOUT}`), click: true, move: 28 },
  { at: 215, to: at("checkout", "up"), click: true, move: 26 },
  // Off the arrow while Find is used from the keyboard.
  { at: 240, to: { x: 560, y: 430 }, move: 18 },
  { at: 306, to: file("found", `${CHECKOUT}.receipt`), click: true, move: 22 },
  { at: 374, to: at("source", `box:${CHECKOUT}.shipping`), move: 22 },
  { at: 424, to: at("card", "view"), click: true, move: 18 },
  { at: 440, to: at("menu", "colour:zone"), click: true, move: 12 },
  { at: 470, to: at("zone", "metrics"), click: true, move: 14 },
  // Down the table, worst first, without clicking: a row's click opens that box instead.
  ...rows.map((id, i) => ({ at: 506 + 9 * i, to: row(id), move: i ? 8 : 20 })),
];

// Find opens on "/" and takes its first result on Enter; the keys show beside its box.
const finder = place("find0", "finder"), result = place(`find${WORD.length}`, "found:0");
const KEYS: Key[] = [
  { at: 229, label: "/", to: { x: result.x + result.w + 16, y: finder.y + finder.h / 2 } },
  { at: 256, label: "Enter", to: { x: result.x + result.w + 16, y: result.y + result.h / 2 } },
];

const card = around("card", ["card", `box:${CHECKOUT}.shipping`], 30);
// The side panel from its title down to the bottom of `key`, so a push-in keeps the title.
const panel = (name: string, key: string): Place => {
  const p = place(name, "panel"), k = place(name, key);
  return { x: p.x, y: p.y, w: p.w, h: k.y + k.h + 16 - p.y };
};

// Wide frames show the whole window and lean in on what there is to read. The code gets
// a glance; the metrics get the time, the table most of it.
const stage = place("card", "stage");
const WIDE: Move[] = [
  { at: 0, to: WHOLE },
  { at: 312, to: panel("source", "source"), ease: 16 },
  // The card and its box, within the graph's part of the window: no code, no file tree.
  { at: 356, to: { x: stage.x + 2, y: card.y + 22, w: stage.w - 4, h: card.h - 45 }, ease: 18 },
  { at: 406, to: around("zone", [...boxes("zone"), "view", "colour:zone", "metrics"], 30), ease: 18 },
  { at: 474, to: panel("metrics", "table"), ease: 18 },
  { at: 556, to: WHOLE, ease: 16 },
];

// Tall frames have room for about half the window's width, so the camera picks a part
// and holds it while the mouse works there, each move a second or more after the last.
// Where a click opens a panel, the camera cuts to it with the screen, as an edit would,
// rather than travel across the window to get there. A crop that reaches into the
// toolbar takes all of it, never half.
const toolbar = place("top", "tree").y;
const whole = (p: Place): Place => (p.y > 0 && p.y < toolbar ? { ...p, y: 0, h: p.h + p.y } : p);
// The up arrow, Find, and the business rules' and the checkout's graphs all sit in this part.
const STAGE: Place = { x: 268, y: 0, w: 800, h: WHOLE.h };
const TREE: Place = { x: 0, y: toolbar, w: 330, h: 300 }; // close on the files, for the click
const MENU: Place = { x: 357, y: 0, w: 790, h: WHOLE.h }; // the View menu, and the graph beside it
const ZONE: Place = MENU; // the graph in its zone colours sits beside the menu, so the camera holds
const TALL: Move[] = [
  { at: 0, to: whole(around("top", boxes("top"), 30)) },
  { at: 78, to: whole(around("orders", boxes("orders"), 40)) },
  { at: 148, to: STAGE, ease: 24 },
  { at: 274, to: TREE, ease: 22 },
  { at: 308, to: panel("source", "source"), ease: 1 },
  { at: 358, to: card, ease: 20 },
  { at: 406, to: MENU, ease: 18 },
  { at: 442, to: ZONE, ease: 14 },
  { at: 472, to: panel("metrics", "table"), ease: 1 },
];

export const App = () => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();
  const l = appLayout(width, height);
  let now = SHOTS[0];
  for (const s of SHOTS) if (s.at <= frame) now = s;
  return (
    <AbsoluteFill>
      <Caption lines={LINES} end={lengthOf("App") - FADE} />
      <Window area={l.window} bar={l.bar} address={`127.0.0.1:8765/${shot(now.name).hash}`}>
        <Screen shots={SHOTS} moves={l.wide ? WIDE : TALL} mouse={MOUSE} keys={KEYS} start={{ x: WHOLE.w - 200, y: WHOLE.h - 40 }} size={l.screen} />
        <div style={{ position: "absolute", inset: 0, background: colour.page, opacity: 0.55 * ramp(frame, RULES, RULES + 12) }} />
      </Window>
      <RulesFile show={ramp(frame, RULES, RULES + 12)} mark={ramp(frame, RULES + 22, RULES + 30)} keyName="receipt" />
    </AbsoluteFill>
  );
};
