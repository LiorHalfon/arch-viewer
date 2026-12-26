// The side panel: opening and closing it, marking what it shows on the diagram, and
// what it shows for a line (its imports), a file (its source, import lines marked)
// and the extraction warnings, as html-builders/source.js writes them. report.js fills
// it with the rest.

/** @import { Import, Source, ViewEdge } from "./types" */

import { api, sourceText } from "./api.js";
import { byLine, lineHtml, lineTitle, sourceHtml, sourceTitle, warningsHtml } from "./html-builders/source.js";
import { edgeKey } from "./layout.js";
import { saveOptions, sizePanel } from "./options.js";
import { enableResize, PANEL_DEFAULT } from "./resize.js";
import { $, $$, projectSummary, short, state, toast } from "./state.js";
import { esc, grammarName, messageOf } from "./text.js";

/** @type {() => void} */
let sourceChanged = () => {};

// Counts every opening of the panel, so a file's text that arrives after the visitor
// opened something else is dropped instead of replacing it.
let opened = 0;

// `changed()` runs when the file shown in the panel changes, so the file drawer can
// mark it.
/** @param {() => void} changed */
export function onSourceChange(changed) {
  sourceChanged = changed;
}

// The highlight.js grammar for one file; an unknown one would throw, so fall back.
/** @param {string} file */
const grammarOf = (file) => {
  const name = grammarName(file);
  return window.hljs?.getLanguage(name) ? name : "plaintext";
};

// Opens with nothing marked on the diagram: a panel about a line, a box or a file marks it
// once this has run.
/**
 * @param {string} titleHtml
 * @param {string} bodyHtml
 */
export function openPanel(titleHtml, bodyHtml, code = false) {
  opened += 1;
  unmark();
  if (!code && state.source) { state.source = null; sourceChanged(); }
  state.metricsPanel = null;  // any panel replaces the metrics panel; openMetricsPanel sets it again
  state.aboutOpen = false;    // and the snapshot's note; openAbout sets it again
  state.planOpen = false;     // and the plan; openPlan sets it again
  $("main").classList.add("with-panel");
  $("panel").hidden = false;
  $("panel-title").innerHTML = titleHtml;
  const body = $("panel-body");
  body.className = `panel-body${code ? " code" : ""}`;
  body.innerHTML = bodyHtml;
  body.scrollTop = 0;
  return body;
}

export function closePanel() {
  opened += 1;
  state.metricsPanel = null;
  state.aboutOpen = false;
  state.planOpen = false;
  $("main").classList.remove("with-panel");
  $("panel").hidden = true;
  if (state.source) { state.source = null; sourceChanged(); }
  unmark();
}

function unmark() {
  state.openLine = null;
  document.querySelectorAll("#graph .selected").forEach((g) => g.classList.remove("selected"));
}

// Marks what the open panel is about on the diagram.
/** @param {string} selector */
export function select(selector) {
  document.querySelectorAll(selector).forEach((g) => g.classList.add("selected"));
}

/**
 * @param {HTMLElement} container
 * @param {Import[]} imports
 */
function wireImports(container, imports) {
  $$(".imports li", container).forEach((li) => {
    const imp = imports[Number(li.dataset.n)];
    li.onclick = () => openSource(imp.importer, imp.line);
  });
}

/** @param {ViewEdge} edge */
export function openEdge(edge) {
  const body = openPanel(lineTitle(edge, short), lineHtml(edge, short));
  // A line drawn again while its panel is open keeps its mark, and stays drawn if quiet.
  state.openLine = edgeKey(edge.source, edge.target);
  select(`#graph g.edge[data-source="${CSS.escape(edge.source)}"][data-target="${CSS.escape(edge.target)}"]`);
  wireImports(body, edge.imports);
}

/**
 * @param {string} module
 * @returns {Promise<Source>}
 */
function fetchSource(module) {
  const q = new URLSearchParams({ module });
  if (state.package) q.set("package", state.package);
  return /** @type {Promise<Source>} */ (api(`/api/source?${q}`));
}

// The file's text as HTML, coloured when highlight.js is on the page.
/**
 * @param {string} text
 * @param {string} grammar
 */
const coloured = (text, grammar) => (window.hljs ? window.hljs.highlight(text, { language: grammar, ignoreIllegals: true }).value : esc(text));

// A third of the way down the panel, with the lines above it to read it by.
/**
 * @param {HTMLElement} body
 * @param {number} line
 */
function scrollToLine(body, line) {
  const lineHeight = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--line")) || 18;
  body.scrollTop = Math.max(0, (line - 1) * lineHeight - body.clientHeight / 3);
}

/**
 * @param {string} module
 * @param {number | null} [line]
 */
export async function openSource(module, line = null) {
  /** @type {Source} */
  let source;
  try {
    source = await fetchSource(module);
  } catch (error) {
    toast(messageOf(error));
    return;
  }
  const mine = ++opened;
  const text = await sourceText(source).catch(() => null);
  if (mine !== opened) return;
  state.source = module;
  sourceChanged();
  if (text === null) {
    openMissing(module, source.file);
    return;
  }
  const grammar = grammarOf(source.file);
  const body = openPanel(sourceTitle(source, short(module), line), sourceHtml({ ...source, text }, line, grammar, coloured(text, grammar)), true);
  select(`#graph g.node[data-id="${CSS.escape(module)}"]`);
  const imported = byLine(source.imports);
  $$(".gutter span.imp", body).forEach((span) => {
    span.onclick = () => {
      const [first] = imported.get(Number(span.dataset.line)) ?? [];
      if (first) openSource(first.imported);
    };
  });
  if (line) scrollToLine(body, line);
}

// A saved map names a file that GitHub no longer serves at the map's commit.
/**
 * @param {string} module
 * @param {string} file
 */
function openMissing(module, file) {
  openPanel(`<h2>${esc(short(module))}</h2><div class="sub">${esc(file)}</div>`,
    '<p class="hint">GitHub no longer has this file at this commit.</p>', true);
  select(`#graph g.node[data-id="${CSS.escape(module)}"]`);
}

export function openWarnings() {
  const warnings = projectSummary().warnings;
  const body = openPanel(
    `<h2>Extraction warnings</h2><div class="sub">not resolved or followed by the analysis or the checker</div>`,
    warningsHtml(warnings),
  );
  $$(".imports li", body).forEach((li) => {
    const w = warnings[Number(li.dataset.n)];
    li.onclick = () => openSource(w.module, w.line);
  });
}

// The close button and the handle that resizes the panel.
export function bindPanel() {
  $("panel-close").onclick = closePanel;
  enableResize($("panel-resize"), {
    width: () => $("panel").getBoundingClientRect().width,
    onResize: sizePanel,
    onDone: saveOptions,
    onReset: () => { sizePanel(PANEL_DEFAULT); saveOptions(); },
  });
}
