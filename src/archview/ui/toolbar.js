// The bars around the diagram: the header's stats and Rules button, the View menu's
// filters and colour scheme, the Export menu, the legend, and the notes under the
// diagram (a pinned focus, the cycles at this level, and at a phone's width the count of
// hidden lines). What they say is made in html-builders/bars.js.

/** @import { View } from "./types" */
/** @import { LegendRow } from "./colour.js" */
/** @import { Options } from "./state.js" */

import { api, viewQuery } from "./api.js";
import { classOf } from "./colour.js";
import { focusOf, tangleLines } from "./cycles.js";
import { clearFocus, drawingBox, hiddenLines, pin, positions, redraw, resetLayout } from "./diagram.js";
import { drawSvg } from "./draw.js";
import { notesHtml, rulesLabel, statsHtml } from "./html-builders/bars.js";
import { clusterFrames } from "./layout.js";
import { stripText, switchText, switchTitle } from "./lines.js";
import { enableFold, NARROW } from "./narrow.js";
import { applyOptions, saveOptions } from "./options.js";
import { openWarnings } from "./panel.js";
import { openAbout, openCycles, openMetricsPanel, openMetricsTable, openRules } from "./report.js";
import { $, $$, $maybe, insideAPackage, projectSummary, sep, short, shownLayout, shownRoot, shownView, state, toast } from "./state.js";
import { cycleText } from "./text.js";
import { renderLegend } from "./widgets.js";

// ---------- the header ----------

/** @param {View} view */
export function stats(view) {
  $("stats").innerHTML = statsHtml(view, projectSummary().warnings, insideAPackage(), state.options.everyLine);
  const button = $maybe("show-warnings");
  if (button) button.onclick = openWarnings;
  const cycles = $maybe("show-cycles");
  if (cycles) cycles.onclick = () => openCycles();
  const every = $maybe("show-lines");
  if (every) every.onclick = switchLines;
  $("opt-lines-row").hidden = !switchText(view, state.options.everyLine);
}

// The header's button, the strip's button and the View menu's checkbox are one option. The
// boxes and the drawing's size never depend on it, so the map stays where it is. The words
// change in place, so the button that was pressed keeps the keyboard's focus.
/** @param {boolean} every */
function showEveryLine(every) {
  setOption("everyLine", every);
  redraw();
  const view = shownView();
  const button = $maybe("show-lines");
  if (button) {
    button.textContent = switchText(view, every);
    button.title = switchTitle(every);
  }
  const strip = stripText(view, every), words = $maybe("strip-lines"), switcher = $maybe("strip-switch");
  if (!strip || !words || !switcher) return;
  words.textContent = strip.words;
  switcher.textContent = strip.button;
}

const switchLines = () => showEveryLine(!state.options.everyLine);

export function rulesButton() {
  const button = $("rules");
  const { html, title, bad } = rulesLabel(projectSummary(), insideAPackage());
  button.hidden = !projectSummary().rules;
  button.classList.toggle("bad", bad);
  button.innerHTML = html;
  button.title = title;
}

// ---------- the notes under the diagram ----------

export function notes() {
  const view = state.view;
  if (!view) return;
  const el = $("notes");
  const strip = matchMedia(NARROW).matches && stripText(view, state.options.everyLine);
  el.innerHTML = notesHtml(state.sticky, view, short, strip);
  el.hidden = !el.innerHTML;
  $$("li[data-cycle]", el).forEach((li) => {
    const n = Number(li.dataset.cycle);
    const cycle = view.cycles[n];
    li.onclick = () => {
      openCycles(n);
      const { ids, edges } = focusOf(cycle, tangleLines(cycle, view.edges, view.nodes).map((l) => l.drawn));
      pin(ids, cycleText(cycle, short), true, null, null, edges);
    };
  });
  const clear = $maybe("clear-focus");
  if (clear) clear.onclick = clearFocus;
  const every = $maybe("strip-switch");
  if (every) every.onclick = switchLines;
}

// ---------- colour and legend ----------

/** @param {string} scheme */
function setScheme(scheme) {
  if (state.sticky?.pick) clearFocus();
  state.options.colour = scheme;
  saveOptions();
  applyOptions();
  redraw();
  legend();
}

/** @param {LegendRow} row */
function pickClass(row) {
  if (state.sticky?.pick === row.key) return clearFocus();
  if (!row.count) return;
  const ids = [...classOf(shownView(), state.options.colour)].filter(([, key]) => key === row.key).map(([id]) => id);
  pin(new Set(ids), row.focus, true, null, row.key);
}

export function legend() {
  if (!state.view) return;
  renderLegend($("legend"), state.view, state.options.colour, {
    picked: state.sticky?.pick ?? null,
    rules: !!projectSummary().rules,
    onScheme: setScheme,
    onPick: pickClass,
    onExplain: openMetricsPanel,
  });
}

// ---------- export (V12) ----------

/**
 * @param {string} name
 * @param {Blob} blob
 */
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

// The view as drawn: moved boxes, routes, hidden lines and colour scheme, in light
// colours, with a legend for the scheme.
function exportSvg() {
  const at = positions();
  const layout = shownLayout();
  const clusters = clusterFrames(layout, at);
  return drawSvg(shownView(), layout, {
    positions: at, routes: state.routes, clusters, box: drawingBox(at, clusters), weighted: true, scheme: state.options.colour, mode: "export",
    quiet: hiddenLines(),
  });
}

/** @param {string} format */
async function exportView(format) {
  /** @type {HTMLDetailsElement} */ ($("export-menu")).open = false;
  const root = shownRoot();
  const base = root.replaceAll(sep(), "-");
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
      if (!ctx) return;
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.scale(scale, scale);
      ctx.drawImage(image, 0, 0);
      canvas.toBlob((blob) => { if (blob) download(`${base}.png`, blob); }, "image/png");
    };
    image.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svgText)}`;
    return;
  }
  const text = /** @type {string} */ (await api(`/api/export?format=${format}&${viewQuery(root)}`));
  try {
    await navigator.clipboard.writeText(text);
    toast(`${format === "dot" ? "DOT" : "Mermaid"} copied to the clipboard`);
  } catch {
    download(`${base}.${format === "dot" ? "dot" : "mmd"}`, new Blob([text], { type: "text/plain" }));
  }
}

// ---------- wiring ----------

// The ⋯ menu that folds the toolbar on a phone's width, the strip that says there what the
// header's numbers no longer do, and the buttons. `onReanalyze` reads the project again.
/** @param {{ onReanalyze: () => void }} handlers */
export function bindButtons({ onReanalyze }) {
  const narrow = matchMedia(NARROW);
  enableFold($("fold"), /** @type {HTMLDetailsElement} */ ($("more")), narrow);
  narrow.addEventListener("change", notes);
  $("reset-layout").onclick = resetLayout;
  $("reanalyze").onclick = onReanalyze;
  $("about").onclick = openAbout;
  $("rules").onclick = openRules;
  $("metrics-table").onclick = openMetricsTable;
}

/**
 * @template {keyof Options} K
 * @param {K} key
 * @param {Options[K]} value
 */
function setOption(key, value) {
  state.options[key] = value;
  delete state.held[key];
  saveOptions();
  applyOptions();
}

// The Export menu, and the View menu's options. `onFilter` shows the view again,
// fitted, after Hide tests or Show third-party packages changes.
/** @param {{ onFilter: () => void }} handlers */
export function bindMenus({ onFilter }) {
  $$("[data-export]").forEach((b) => { b.onclick = () => exportView(/** @type {string} */ (b.dataset.export)); });
  /** @type {(id: string, key: "tests" | "externals" | "legend", refilter: boolean) => void} */
  const option = (id, key, refilter) => {
    $(id).onchange = () => {
      setOption(key, /** @type {HTMLInputElement} */ ($(id)).checked);
      if (refilter) onFilter();
    };
  };
  option("opt-tests", "tests", true);
  option("opt-externals", "externals", true);
  $("opt-lines").onchange = () => showEveryLine(/** @type {HTMLInputElement} */ ($("opt-lines")).checked);
  /** @type {NodeListOf<HTMLInputElement>} */ (document.querySelectorAll('input[name="colour"]')).forEach((r) => { r.onchange = () => setScheme(r.value); });
  option("opt-legend", "legend", false);
}

// A click outside an open menu closes it.
export function bindMenuClosing() {
  document.addEventListener("click", (e) => {
    const menus = /** @type {NodeListOf<HTMLDetailsElement>} */ (document.querySelectorAll("details.menu[open]"));
    menus.forEach((d) => { if (!d.contains(/** @type {Node} */ (e.target))) d.open = false; });
  });
}
