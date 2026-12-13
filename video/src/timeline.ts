// How long each scene runs, in frames at 30 per second. Plain data with no imports, so
// scripts/render.mjs can read it with Node's type stripping to pick frames to check.

export const FADE = 12; // frames each cut cross-fades; a transition shortens the timeline by this

export const SCENES = [
  { name: "Title", length: 75 },
  { name: "Packages", length: 175 },
  { name: "Kitchen", length: 115 },
  { name: "Stations", length: 210 },
  { name: "Check", length: 200 },
  { name: "Select", length: 185 },
  { name: "End", length: 120 },
] as const;

export type SceneName = (typeof SCENES)[number]["name"];

export const DURATION = SCENES.reduce((sum, s) => sum + s.length, 0) - FADE * (SCENES.length - 1);

// Where each scene starts, and two frames in it to check as stills: midway, and near
// its end once everything is in.
export const STARTS = SCENES.map((_, i) => SCENES.slice(0, i).reduce((at, p) => at + p.length - FADE, 0));
export const CHECKPOINTS = SCENES.flatMap((s, i) => [0.45, 0.9].map((t) => STARTS[i] + Math.round(s.length * t)));
