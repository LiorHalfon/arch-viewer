// How long each scene runs, in frames at 30 per second. Plain data with no imports, so
// scripts/render.mjs can read it with Node's type stripping to pick frames to check.
//
// The whole runs as long as the music (public/music, 43.6 s at about 103 beats a minute),
// and each cut's midpoint falls on one of its bars, every 2.32 s or about 70 frames.

export const FADE = 12; // frames each cut cross-fades; a transition shortens the timeline by this

export const SCENES = [
  { name: "Title", length: 92 },
  { name: "App", length: 639 },
  { name: "Check", length: 394 }, // the check's whole message stays up about 10 s, to read it without pausing
  { name: "Select", length: 134 },
  { name: "End", length: 96 },
] as const;

export type SceneName = (typeof SCENES)[number]["name"];

// How long a scene runs, and so when its captions must be gone before the cut.
export const lengthOf = (name: SceneName) => SCENES.find((s) => s.name === name)?.length ?? 0;

export const DURATION = SCENES.reduce((sum, s) => sum + s.length, 0) - FADE * (SCENES.length - 1);

// Where each scene starts, and two frames in it to check as stills: midway, and near
// its end once everything is in.
export const STARTS = SCENES.map((_, i) => SCENES.slice(0, i).reduce((at, p) => at + p.length - FADE, 0));
export const CHECKPOINTS = SCENES.flatMap((s, i) => [0.45, 0.9].map((t) => STARTS[i] + Math.round(s.length * t)));
