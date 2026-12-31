import { AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { Caption } from "../components/Caption";
import { ramp } from "../motion";
import { appLayout, colour, mono, sans } from "../theme";
import { FADE, lengthOf } from "../timeline";

const PATH = "/fastapi/fastapi"; // the repo scripts/capture-repo.mjs takes the picture of
const FROM = "github.com", TO = "archkeep.dev";
const PICK = 34, TYPE = 44, TYPED = 64, OPEN = 74; // select the site, type ours over it, open it
const FIELD = 92, GAP = 16;

// Any public repo's address, with github.com swapped for archkeep.dev, opens its map.
export const Repo = () => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();
  const l = appLayout(width, height);
  const w = l.window;
  const open = ramp(frame, OPEN, OPEN + 14);
  const typing = frame >= TYPE;
  const site = typing ? TO.slice(0, Math.max(1, Math.round(ramp(frame, TYPE, TYPED) * TO.length))) : FROM;
  const picked = typing ? 0 : ramp(frame, PICK, PICK + 4);
  const map = { top: FIELD + GAP, height: w.h - FIELD - GAP };
  return (
    <AbsoluteFill style={{ fontFamily: sans }}>
      <Caption lines={[{ at: FADE, headline: "See any public Python repo", sub: "Swap github.com for archkeep.dev in its address", subAt: FADE + 8 }]} end={lengthOf("Repo") - FADE} />
      <div style={{ position: "absolute", left: w.x, top: w.y, width: w.w, height: w.h }}>
        <div style={{
          position: "absolute", left: 0, top: interpolate(open, [0, 1], [(w.h - FIELD) / 2 - 60, 0]), width: w.w, height: FIELD, boxSizing: "border-box", borderRadius: FIELD / 2,
          display: "flex", alignItems: "center", justifyContent: "center", background: colour.card, border: `3px solid ${typing ? colour.blue : colour.line}`,
          boxShadow: "0 12px 30px rgba(15,20,25,.10)", fontFamily: mono, fontSize: l.wide ? 46 : 40, color: colour.muted, whiteSpace: "pre", opacity: ramp(frame, 6, 16),
        }}>
          <span style={{ color: typing ? colour.blue : colour.ink, fontWeight: typing ? 700 : 400, background: `rgba(47, 111, 179, ${0.25 * picked})`, borderRadius: 6 }}>{site}</span>
          <span style={{ width: 3, height: "50%", background: colour.blue, opacity: typing && frame < OPEN ? 1 : 0 }} />
          {PATH}
        </div>
        <div style={{
          position: "absolute", left: 0, top: map.top, width: w.w, height: map.height, borderRadius: 16, overflow: "hidden", background: colour.page,
          boxShadow: "0 30px 80px rgba(15,20,25,.20), 0 0 0 1px rgba(15,20,25,.10)", opacity: open, transform: `translateY(${(1 - open) * 40}px)`,
        }}>
          <Img src={staticFile(`repo/${l.wide ? "wide" : "tall"}.png`)} style={{ width: "100%", height: "100%", objectFit: "cover" }} />
        </div>
      </div>
    </AbsoluteFill>
  );
};
