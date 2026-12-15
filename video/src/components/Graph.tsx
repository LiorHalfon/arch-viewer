import type { CSSProperties } from "react";
import type { Box, Drawing } from "../generated/archview";
import type { Rect } from "../theme";

export type Camera = { focus?: Box; zoom: number; t: number };
export type Point = { x: number; y: number };

const centre = (b: Box): Point => ({ x: b.x + b.w / 2, y: b.y + b.h / 2 });
const mix = (a: number, b: number, t: number) => a + (b - a) * t;

// Fit the drawing into `area`, then move the camera toward `focus` and zoom in by
// `zoom` as `t` goes from 0 to 1. Returns the transform and how to place a point of
// the drawing on screen, for the pointer.
export function frame(drawing: Drawing, area: Rect, camera: Camera = { zoom: 1, t: 0 }) {
  const fit = Math.min(area.w / drawing.width, area.h / drawing.height) * 0.92;
  const whole = centre({ x: 0, y: 0, w: drawing.width, h: drawing.height });
  const target = camera.focus ? centre(camera.focus) : whole;
  const c = { x: mix(whole.x, target.x, camera.t), y: mix(whole.y, target.y, camera.t) };
  const k = fit * mix(1, camera.zoom, camera.t);
  const mid = { x: area.x + area.w / 2, y: area.y + area.h / 2 };
  return {
    transform: `translate(${mid.x}px, ${mid.y}px) scale(${k}) translate(${-c.x}px, ${-c.y}px)`,
    place: (p: Point): Point => ({ x: mid.x + k * (p.x - c.x), y: mid.y + k * (p.y - c.y) }),
  };
}

// The viewer's own drawing, with per-frame CSS: `css` is written against the drawing's
// own classes and data attributes (g.node[data-id], g.edge.cycle, g.edge.violation),
// scoped to this graph so two graphs can cross-fade.
export const Graph = ({ id, drawing, area, camera, css = "", style }: {
  id: string;
  drawing: Drawing;
  area: Rect;
  camera?: Camera;
  css?: string;
  style?: CSSProperties;
}) => {
  const scope = `graph-${id}`;
  const scoped = css.replace(/(^|})\s*([^{}]+){/g, (_, brace: string, sel: string) =>
    `${brace} ${sel.split(",").map((s) => `.${scope} ${s.trim()}`).join(", ")} {`);
  return (
    <div style={{ position: "absolute", inset: 0, overflow: "hidden", ...style }}>
      <style>{`.${scope} svg rect[fill="#ffffff"]:first-child{fill:transparent} .${scope} g{transition:none}${scoped}`}</style>
      <div
        className={scope}
        style={{ position: "absolute", left: 0, top: 0, transformOrigin: "0 0", transform: frame(drawing, area, camera).transform }}
        dangerouslySetInnerHTML={{ __html: drawing.svg }}
      />
    </div>
  );
};
