// The bars around the diagram: the header's stats and Rules button, the View menu's
// filters and colour scheme, the Export menu, the legend, and the notes under the
// diagram (a pinned focus and the cycles at this level). What they say is made in
// barshtml.js.

import { api, viewQuery } from "./api.js";
import { notesHtml, rulesLabel, statsHtml } from "./barshtml.js";
import { classOf } from "./colour.js";
import { clearFocus, drawingBox, pin, positions, redraw, resetLayout } from "./diagram.js";
import { drawSvg } from "./draw.js";
import { clusterFrames } from "./layout.js";
import { enableFold, NARROW } from "./narrow.js";
import { applyOptions, saveOptions } from "./options.js";
import { openWarnings } from "./panel.js";
import { openAbout, openCycles, openMetricsPanel, openMetricsTable, openRules } from "./report.js";
import { $, insideAPackage, sep, short, state, toast } from "./state.js";
import { cycleText } from "./text.js";
import { renderLegend } from "./widgets.js";

// ---------- the header ----------

export function stats(view) {
  $("stats").innerHTML = statsHtml(view, state.project.warnings, insideAPackage());
  const button = $("show-warnings");
  if (button) button.onclick = openWarnings;
  const cycles = $("show-cycles");
  if (cycles) cycles.onclick = () => openCycles();
}

export function rulesButton() {
  const button = $("rules");
  const { html, title, bad } = rulesLabel(state.project, insideAPackage());
  button.hidden = !state.project.rules;
  button.classList.toggle("bad", bad);
  button.innerHTML = html;
  button.title = title;
}

// ---------- the notes under the diagram ----------

export function notes() {
  const view = state.view;
  const el = $("notes");
  el.innerHTML = notesHtml(state.sticky, view.cycles, short);
  el.hidden = !el.innerHTML;
  el.querySelectorAll("li[data-cycle]").forEach((li) => {
    const n = Number(li.dataset.cycle);
    const cycle = view.cycles[n];
    li.onclick = () => {
      openCycles(n);
      pin(new Set(cycle), cycleText(cycle, short), false);
    };
  });
  const clear = $("clear-focus");
  if (clear) clear.onclick = clearFocus;
}

// ---------- colour and legend ----------

function setScheme(scheme) {
  if (state.sticky?.pick) clearFocus();
  state.options.colour = scheme;
  saveOptions();
  applyOptions();
  redraw();
  legend();
}

function pickClass(row) {
  if (state.sticky?.pick === row.key) return clearFocus();
  if (!row.count) return;
  const ids = [...classOf(state.view, state.options.colour)].filter(([, key]) => key === row.key).map(([id]) => id);
  pin(new Set(ids), row.focus, true, null, row.key);
}

export function legend() {
  if (!state.view) return;
  renderLegend($("legend"), state.view, state.options.colour, {
    picked: state.sticky?.pick ?? null,
    onScheme: setScheme,
    onPick: pickClass,
    onExplain: openMetricsPanel,
  });
}

// ---------- export (V12) ----------

function download(name, blob) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// The view as drawn: moved boxes, routes and colour scheme, in light colours, with a
// legend for the scheme.
function exportSvg() {
  const at = positions();
  const clusters = clusterFrames(state.layout, at);
  return drawSvg(state.view, state.layout, {
    positions: at, routes: state.routes, clusters, box: drawingBox(at, clusters), weighted: true, scheme: state.options.colour, mode: "export",
  });
}

async function exportView(format) {
  $("export-menu").open = false;
  const base = state.root.replaceAll(sep(), "-");
  if (format === "svg" || format === "png") {
    if (!state.layout) return toast("Nothing to export at this level");
    const svgText = exportSvg();
    if (format === "svg") return download(`${base}.svg`, new Blob([svgText], { type: "image/svg+xml" }));
    const image = new Image();
    image.onload = () => {
      const scale = 2;
      const canvas = document.createElement("canvas");
      canvas.width = image.width * scale;
      canvas.height = image.height * scale;
      const ctx = canvas.getContext("2d");
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.scale(scale, scale);
      ctx.drawImage(image, 0, 0);
      canvas.toBlob((blob) => download(`${base}.png`, blob), "image/png");
    };
    image.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svgText)}`;
    return;
  }
  const text = await api(`/api/export?format=${format}&${viewQuery(state.root)}`);
  try {
    await navigator.clipboard.writeText(text);
    toast(`${format === "dot" ? "DOT" : "Mermaid"} copied to the clipboard`);
  } catch {
    download(`${base}.${format === "dot" ? "dot" : "mmd"}`, new Blob([text], { type: "text/plain" }));
  }
}

// ---------- wiring ----------

// The ⋯ menu that folds the toolbar on a phone's width, and the buttons beside it.
// `onReanalyze` reads the project again.
export function bindButtons({ onReanalyze }) {
  enableFold($("fold"), $("more"), matchMedia(NARROW));
  $("reset-layout").onclick = resetLayout;
  $("reanalyze").onclick = onReanalyze;
  $("about").onclick = openAbout;
  $("rules").onclick = openRules;
  $("metrics-table").onclick = openMetricsTable;
}

// The Export menu, and the View menu's options. `onFilter` shows the view again,
// fitted, after Hide tests or Show third-party packages changes.
export function bindMenus({ onFilter }) {
  document.querySelectorAll("[data-export]").forEach((b) => { b.onclick = () => exportView(b.dataset.export); });
  const option = (id, key, refilter) => {
    $(id).onchange = () => {
      state.options[key] = $(id).checked;
      delete state.held[key];
      saveOptions();
      applyOptions();
      if (refilter) onFilter();
    };
  };
  option("opt-tests", "tests", true);
  option("opt-externals", "externals", true);
  document.querySelectorAll('input[name="colour"]').forEach((r) => { r.onchange = () => setScheme(r.value); });
  option("opt-legend", "legend", false);
}

// A click outside an open menu closes it.
export function bindMenuClosing() {
  document.addEventListener("click", (e) => {
    document.querySelectorAll("details.menu[open]").forEach((d) => { if (!d.contains(e.target)) d.open = false; });
  });
}
