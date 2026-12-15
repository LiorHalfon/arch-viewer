import { loadFont as loadInter } from "@remotion/google-fonts/Inter";
import { loadFont as loadMono } from "@remotion/google-fonts/JetBrainsMono";

export const FPS = 30;

export const sans = loadInter("normal", { weights: ["400", "600", "700"], subsets: ["latin"] }).fontFamily;
export const mono = loadMono("normal", { weights: ["400", "700"], subsets: ["latin"] }).fontFamily;

// The viewer's own light palette (src/archview/ui/app.css), so the frames match the tool.
export const colour = {
  page: "#f6f7f9",
  ink: "#1d232b",
  muted: "#5f6b7a",
  red: "#c62828",
  blue: "#2f6fb3",
  green: "#127a52",
  greenBg: "#e3f5ec",
  terminal: "#0f1419",
  terminalInk: "#e3e7ec",
  card: "#ffffff",
  line: "#d9dee5",
};

export type Rect = { x: number; y: number; w: number; h: number };

// The scene in the real viewer: a browser window holding the captured screens, with the
// caption above it. Wide frames keep the window's content at the capture's shape
// (scripts/capture.mjs), so all of the viewer shows; tall ones crop to what matters.
export function appLayout(width: number, height: number) {
  const wide = width > height;
  const story = height > 1600;
  const bar = wide ? 40 : 46;
  const window: Rect = wide
    ? { x: 140, y: 236, w: 1640, h: 812 }
    : story ? { x: 40, y: 620, w: 1000, h: 960 } : { x: 40, y: 330, w: 1000, h: 980 };
  const caption: Rect = wide
    ? { x: 140, y: 52, w: 1640, h: 160 }
    : story ? { x: 60, y: 250, w: 960, h: 340 } : { x: 60, y: 56, w: 960, h: 250 };
  return { wide, bar, window, caption, screen: { w: window.w, h: window.h - bar }, headline: wide ? 64 : 70, sub: wide ? 38 : 44 };
}
