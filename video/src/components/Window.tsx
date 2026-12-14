import type { ReactNode } from "react";
import { colour, type Rect, sans } from "../theme";

// A plain browser window: three dots, the address, and what it shows below.
export const Window = ({ area, bar, address, children, background = colour.page }: {
  area: Rect;
  bar: number;
  address: string;
  children: ReactNode;
  background?: string;
}) => (
  <div style={{
    position: "absolute", left: area.x, top: area.y, width: area.w, height: area.h, borderRadius: 16, overflow: "hidden",
    background: colour.card, boxShadow: "0 30px 80px rgba(15,20,25,.20), 0 0 0 1px rgba(15,20,25,.10)",
  }}>
    <div style={{ height: bar, display: "flex", alignItems: "center", gap: 9, padding: "0 18px", background: "#eceff3", borderBottom: `1px solid ${colour.line}` }}>
      {["#ff5f57", "#febc2e", "#28c840"].map((c) => <span key={c} style={{ width: 13, height: 13, borderRadius: 7, background: c }} />)}
      <div style={{ flex: 1, display: "flex", justifyContent: "center", paddingRight: 70 }}>
        <div style={{ background: colour.card, borderRadius: 8, padding: "3px 22px", fontFamily: sans, fontSize: bar * 0.45, color: colour.muted }}>{address}</div>
      </div>
    </div>
    <div style={{ position: "relative", height: area.h - bar, overflow: "hidden", background }}>{children}</div>
  </div>
);
