// The bars around the diagram: the header's stats and Rules button, the View menu's
// filters and colour scheme, the Export menu, the legend, and the notes under the
// diagram (a pinned focus and the cycles at this level).

import { api, viewQuery } from "./api.js";
import { classOf } from "./colour.js";
import { clearFocus, drawingBox, hiddenLines, pin, positions, redraw, resetLayout } from "./diagram.js";
import { drawSvg } from "./draw.js";
import { clusterFrames } from "./layout.js";
import { switchText } from "./lines.js";
import { enableFold, NARROW } from "./narrow.js";
import { applyOptions, saveOptions } from "./options.js";
import { openWarnings } from "./panel.js";
import { openAbout, openCycles, openMetricsPanel, openMetricsTable, openRules } from "./report.js";
import { $, insideAPackage, sep, short, state, toast } from "./state.js";
import { cycleNote, cycleText, esc, plural, warningSummary } from "./text.js";
import { renderLegend } from "./widgets.js";

// ---------- the header ----------

export function stats(view) {
  const switched = switchText(view, state.options.everyLine);
  const lines = switched ? `, <button class="link plain" id="show-lines" title="A longer chain of imports already connects these boxes. Point at a box to see all of its lines.">${switched}</button>` : "";
  const parts = [plural(view.nodes.length, "box", "boxes"), plural(view.edges.length, "dependency", "dependencies") + lines];
  parts.push(view.cycles.length ? `<button class="link bad" id="show-cycles" title="List the cycles at this level">${plural(view.cycles.length, "cycle")}</button>` : "no cycles");
  const violations = view.edges.filter((e) => e.violation).length;
  if (violations) parts.push(`<span class="bad">${plural(violations, "rule break")}</span>`);
  const warnings = state.project.warnings;
  if (warnings.length) {
    const scoped = insideAPackage();
    const title = "Imports the analysis could not resolve or follow" + (scoped ? " - workspace-wide, not just this package" : "");
    parts.push(`<button class="link" id="show-warnings" title="${esc(title)}">⚠ ${scoped ? "workspace: " : ""}${warningSummary(warnings)}</button>`);
  }
  $("stats").innerHTML = parts.join(" · ");
  const button = $("show-warnings");
  if (button) button.onclick = openWarnings;
  const cycles = $("show-cycles");
  if (cycles) cycles.onclick = () => openCycles();
  const every = $("show-lines");
  if (every) every.onclick = () => showEveryLine(!state.options.everyLine);
  $("opt-lines-row").hidden = !switched;
}

// The header's button and the View menu's checkbox are one option. The boxes and the
// drawing's size never depend on it, so the map stays where it is.
function showEveryLine(every) {
  setOption("everyLine", every);
  redraw();
  $("show-lines").textContent = switchText(state.view, every);
}

export function rulesButton() {
  const button = $("rules");
  const p = state.project;
  const scoped = insideAPackage();
  const prefix = scoped ? "Workspace rules" : "Rules";
  button.hidden = !p.rules;
  button.classList.toggle("bad", p.failing > 0 || !!p.rules_error);
  // On a phone's width the count alone says it, so the crumbs keep their room (V22).
  button.innerHTML = p.rules_error ? `${prefix} ⚠` : p.failing ? `<span class="wide-only">${prefix}: </span>${p.failing} failing` : `${prefix} ✓`;
  const base = p.rules_error || `archview check against ${p.rules}`;
  button.title = scoped ? `${base} - counts every package in the workspace, not just this one` : base;
}

// ---------- the notes under the diagram ----------

export function notes() {
  const view = state.view;
  const el = $("notes");
  const sections = [];
  if (state.sticky) {
    sections.push(`<section class="focus-bar">Focus: <strong>${esc(state.sticky.label)}</strong> <button id="clear-focus">Clear</button></section>`);
  }
  if (view.cycles.length) {
    sections.push(`<section><h2>Cycles at this level</h2><ul>${view.cycles
      .map((c, i) => `<li data-cycle="${i}" title="Highlight">${esc(cycleNote(c, view.edges, short))}</li>`).join("")}</ul></section>`);
  }
  el.hidden = sections.length === 0;
  el.innerHTML = sections.join("");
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

// The view as drawn: moved boxes, routes, hidden lines and colour scheme, in light
// colours, with a legend for the scheme.
function exportSvg() {
  const at = positions();
  const clusters = clusterFrames(state.layout, at);
  return drawSvg(state.view, state.layout, {
    positions: at, routes: state.routes, clusters, box: drawingBox(at, clusters), weighted: true, scheme: state.options.colour, mode: "export",
    quiet: hiddenLines(),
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

function setOption(key, value) {
  state.options[key] = value;
  delete state.held[key];
  saveOptions();
  applyOptions();
}

// The Export menu, and the View menu's options. `onFilter` shows the view again,
// fitted, after Hide tests or Show third-party packages changes.
export function bindMenus({ onFilter }) {
  document.querySelectorAll("[data-export]").forEach((b) => { b.onclick = () => exportView(b.dataset.export); });
  const option = (id, key, refilter) => {
    $(id).onchange = () => {
      setOption(key, $(id).checked);
      if (refilter) onFilter();
    };
  };
  option("opt-tests", "tests", true);
  option("opt-externals", "externals", true);
  $("opt-lines").onchange = () => showEveryLine($("opt-lines").checked);
  document.querySelectorAll('input[name="colour"]').forEach((r) => { r.onchange = () => setScheme(r.value); });
  option("opt-legend", "legend", false);
}

// A click outside an open menu closes it.
export function bindMenuClosing() {
  document.addEventListener("click", (e) => {
    document.querySelectorAll("details.menu[open]").forEach((d) => { if (!d.contains(e.target)) d.open = false; });
  });
}
