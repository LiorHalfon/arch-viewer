// The side panel: opening and closing it, marking what it shows on the diagram, and
// what it shows for a line (its imports), a file (its source, import lines marked)
// and the extraction warnings. report.js fills it with the rest.

import { api, sourceText } from "./api.js";
import { saveOptions, sizePanel } from "./options.js";
import { enableResize, PANEL_DEFAULT } from "./resize.js";
import { $, short, state, toast } from "./state.js";
import { chainText, esc, grammarName, plural, WARNING_LABELS } from "./text.js";

let sourceChanged = () => {};

// Counts every opening of the panel, so a file's text that arrives after the visitor
// opened something else is dropped instead of replacing it.
let opened = 0;

// `changed()` runs when the file shown in the panel changes, so the file drawer can
// mark it.
export function onSourceChange(changed) {
  sourceChanged = changed;
}

// The highlight.js grammar for one file; an unknown one would throw, so fall back.
const grammarOf = (file) => {
  const name = grammarName(file);
  return window.hljs && hljs.getLanguage(name) ? name : "plaintext";
};

export function openPanel(titleHtml, bodyHtml, code = false) {
  opened += 1;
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
  document.querySelectorAll("#graph .selected").forEach((g) => g.classList.remove("selected"));
}

export function select(selector) {
  document.querySelectorAll("#graph .selected").forEach((g) => g.classList.remove("selected"));
  if (selector) document.querySelectorAll(selector).forEach((g) => g.classList.add("selected"));
}

export function importItems(imports, showTarget) {
  return imports.map((i, n) => {
    const flags = [i.violation && '<span class="badge warn">breaks a rule</span>', i.type_checking && '<span class="badge flag">type checking</span>', i.lazy && '<span class="badge flag">inside a function</span>'].filter(Boolean).join(" ");
    return `<li data-n="${n}" class="${i.violation ? "violation" : ""}">
      <div class="where">${esc(i.file)}:${i.line} ${flags}</div>
      <div class="text">${esc(i.text.trim())}</div>
      ${showTarget ? `<div class="target">${esc(i.importer)} → ${esc(i.imported)}</div>` : ""}
    </li>`;
  }).join("");
}

function wireImports(container, imports) {
  container.querySelectorAll(".imports li").forEach((li) => {
    const imp = imports[Number(li.dataset.n)];
    li.onclick = () => openSource(imp.importer, imp.line);
  });
}

export function openEdge(edge) {
  select(`#graph g.edge[data-source="${CSS.escape(edge.source)}"][data-target="${CSS.escape(edge.target)}"]`);
  const badges = [
    edge.violation && '<span class="badge warn">breaks a rule</span>',
    edge.in_cycle && '<span class="badge">cycle</span>',
    edge.abstract && '<span class="badge abs">abstraction</span>',
  ].filter(Boolean).join(" ");
  // Each rule the line breaks, with why it matters when the rules file says (ADR 0031).
  const rules = (edge.removing ? [] : edge.rules || []).map((r) => `<div class="line-rule"><div class="sub">[${esc(r.rule)}]</div>`
    + `${r.chain ? `<div class="chain">${esc(chainText(r, short))}</div>` : ""}${r.reason ? `<div class="reason"><b>Why:</b> ${esc(r.reason)}</div>` : ""}</div>`).join("");
  const body = openPanel(
    `<h2>${esc(short(edge.source))} → ${esc(short(edge.target))} ${badges}</h2>
     <div class="sub">${plural(edge.count, "import")}</div>`,
    `${rules}<ul class="imports">${importItems(edge.imports, true)}</ul>`,
  );
  wireImports(body, edge.imports);
}

function warningTooltip(w) {
  if (w.kind === "unreadable_file") return `unreadable file: ${w.target}`;
  return w.kind === "unresolved_import" ? "unresolved import: not resolved" : "dynamic import: not followed";
}

// Items keyed by the line they are on.
function byLine(items) {
  const lines = new Map();
  items.forEach((i) => {
    if (!lines.has(i.line)) lines.set(i.line, []);
    lines.get(i.line).push(i);
  });
  return lines;
}

export async function openSource(module, line = null) {
  let source;
  try {
    const q = new URLSearchParams({ module });
    if (state.package) q.set("package", state.package);
    source = await api(`/api/source?${q}`);
  } catch (error) {
    toast(error.message);
    return;
  }
  const mine = ++opened;
  let text;
  try {
    text = await sourceText(source);
  } catch {
    text = null;
  }
  if (mine !== opened) return;
  select(`#graph g.node[data-id="${CSS.escape(module)}"]`);
  state.source = module;
  sourceChanged();
  if (text === null) {
    openPanel(`<h2>${esc(short(module))}</h2><div class="sub">${esc(source.file)}</div>`,
      '<p class="hint">GitHub no longer has this file at this commit.</p>', true);
    return;
  }
  source = { ...source, text };
  const lines = source.text.split("\n");
  if (lines.length && lines[lines.length - 1] === "") lines.pop();
  const imported = byLine(source.imports);
  const warned = byLine(source.warnings);
  const grammar = grammarOf(source.file);
  const highlighted = window.hljs
    ? hljs.highlight(source.text, { language: grammar, ignoreIllegals: true }).value
    : esc(source.text);
  const gutter = lines.map((_, i) => {
    const n = i + 1;
    const imports = imported.get(n);
    if (imports) {
      const title = imports.map((x) => `imports ${x.imported}${x.violation ? " (breaks a rule)" : ""}`).join("\n");
      return `<span class="imp" data-line="${n}" title="${esc(title)} (click to open)">${n}</span>`;
    }
    const atLine = warned.get(n);
    return atLine ? `<span title="${esc(atLine.map(warningTooltip).join(" · "))}">${n}⚠</span>` : `<span>${n}</span>`;
  }).join("");
  const bar = (n, cls) => `<div class="mark ${cls}" style="top:calc(8px + ${n - 1} * var(--line))"></div>`;
  const marks = [...imported.entries()].map(([n, imps]) => bar(n, imps.some((x) => x.violation) ? "target" : "")).join("")
    + (line ? bar(line, "target") : "");

  const flags = source.abstract ? ' <span class="badge abs">abstract</span>' : "";
  const body = openPanel(
    `<h2>${esc(short(module))}${flags}</h2><div class="sub">${esc(source.file)}${line ? `:${line}` : ""}</div>`,
    `<div class="source">${marks}<div class="gutter">${gutter}</div><pre><code class="hljs language-${grammar}">${highlighted}</code></pre></div>`,
    true,
  );
  body.querySelectorAll(".gutter span.imp").forEach((span) => {
    span.onclick = () => openSource(imported.get(Number(span.dataset.line))[0].imported);
  });
  if (line) {
    const lineHeight = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--line")) || 18;
    body.scrollTop = Math.max(0, (line - 1) * lineHeight - body.clientHeight / 3);
  }
}

function warningTarget(w) {
  if (w.kind === "unreadable_file") return `${esc(w.target)}; its imports are missing`;
  if (w.kind === "unresolved_import") return `could not resolve ${esc(w.target)}`;
  return w.target ? `target ${esc(w.target)}` : "target not a literal";
}

export function openWarnings() {
  const warnings = state.project.warnings;
  const body = openPanel(
    `<h2>Extraction warnings</h2><div class="sub">not resolved or followed by the analysis or the checker</div>`,
    `<ul class="imports">${warnings.map((w, n) => `<li data-n="${n}">
        <div class="where">${esc(w.file)}:${w.line} <span class="badge flag">${esc(WARNING_LABELS[w.kind] || w.kind)}</span></div>
        <div class="text">${esc(w.text)}</div>
        <div class="target">${warningTarget(w)}</div></li>`).join("")}</ul>`,
  );
  body.querySelectorAll(".imports li").forEach((li) => {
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
