// The HTML of what the side panel shows of the source: lists of imports, a line's own
// imports with the rules it breaks, a file with its import lines marked, and the
// extraction warnings.

/** @import { Import, LineRule, ModelImport, ReadSource, Source, ViewEdge, Warning } from "../types" */

/** @typedef {ModelImport & { violation?: boolean }} Listed  an import in a list: a line's, or a problem's */

import { chainText, esc, plural, WARNING_LABELS } from "../text.js";

// ---------- imports ----------

// A row's data-n is its place in `imports`.
/**
 * @param {Listed[]} imports
 * @param {boolean} showTarget
 */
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

/** @param {ViewEdge} edge */
const cycleBadge = (edge) => `<span class="badge">${edge.against ? "in a cycle, against the flow" : "cycle"}</span>`;

/**
 * @param {ViewEdge} edge
 * @param {(id: string) => string} short
 */
export function lineTitle(edge, short) {
  const badges = [
    edge.violation && '<span class="badge warn">breaks a rule</span>',
    edge.in_cycle && cycleBadge(edge),
    edge.abstract && '<span class="badge abs">abstraction</span>',
  ].filter(Boolean).join(" ");
  return `<h2>${esc(short(edge.source))} → ${esc(short(edge.target))} ${badges}</h2>
     <div class="sub">${plural(edge.count, "import")}</div>`;
}

/**
 * @param {LineRule} rule
 * @param {(id: string) => string} short
 */
function brokenRule(rule, short) {
  const chain = rule.chain ? `<div class="chain">${esc(chainText(rule, short))}</div>` : "";
  const why = rule.reason ? `<div class="reason"><b>Why:</b> ${esc(rule.reason)}</div>` : "";
  return `<div class="line-rule"><div class="sub">[${esc(rule.rule)}]</div>${chain}${why}</div>`;
}

// Each rule the line breaks, with why it matters when the rules file says (ADR 0031),
// then its imports. A line the plan removes breaks nothing any more.
/**
 * @param {ViewEdge} edge
 * @param {(id: string) => string} short
 */
export function lineHtml(edge, short) {
  const rules = edge.removing ? [] : edge.rules || [];
  return `${rules.map((r) => brokenRule(r, short)).join("")}<ul class="imports">${importItems(edge.imports, true)}</ul>`;
}

// ---------- a file ----------

/** @param {Warning} w */
function warningTooltip(w) {
  if (w.kind === "unreadable_file") return `unreadable file: ${w.target}`;
  return w.kind === "unresolved_import" ? "unresolved import: not resolved" : "dynamic import: not followed";
}

// Items keyed by the line they are on.
/**
 * @template {{ line: number }} Item
 * @param {Item[]} items
 */
export function byLine(items) {
  /** @type {Map<number, Item[]>} */
  const lines = new Map();
  items.forEach((i) => {
    const here = lines.get(i.line);
    if (here) here.push(i);
    else lines.set(i.line, [i]);
  });
  return lines;
}

// The number beside line `n`: one with imports opens what it imports.
/**
 * @param {number} n
 * @param {Import[] | undefined} imports
 * @param {Warning[] | undefined} warnings
 */
function lineNumber(n, imports, warnings) {
  if (imports) {
    const title = imports.map((x) => `imports ${x.imported}${x.violation ? " (breaks a rule)" : ""}`).join("\n");
    return `<span class="imp" data-line="${n}" title="${esc(title)} (click to open)">${n}</span>`;
  }
  return warnings ? `<span title="${esc(warnings.map(warningTooltip).join(" · "))}">${n}⚠</span>` : `<span>${n}</span>`;
}

/**
 * @param {number} n
 * @param {string} cls
 */
const bar = (n, cls) => `<div class="mark ${cls}" style="top:calc(8px + ${n - 1} * var(--line))"></div>`;

// How many lines a text has, the empty one after a last newline left out.
/** @param {string} text */
const lineCount = (text) => text.split("\n").length - (text.endsWith("\n") || text === "" ? 1 : 0);

/**
 * @param {Source} source
 * @param {string} name
 * @param {number | null} line
 */
export function sourceTitle(source, name, line) {
  const flags = source.abstract ? ' <span class="badge abs">abstract</span>' : "";
  return `<h2>${esc(name)}${flags}</h2><div class="sub">${esc(source.file)}${line ? `:${line}` : ""}</div>`;
}

// `code` is the file's text as HTML, coloured by `grammar`; `line` the one it was opened
// at, or null.
/**
 * @param {ReadSource} source
 * @param {number | null} line
 * @param {string} grammar
 * @param {string} code
 */
export function sourceHtml(source, line, grammar, code) {
  const imported = byLine(source.imports);
  const warned = byLine(source.warnings);
  const numbers = Array.from({ length: lineCount(source.text) }, (_, i) => lineNumber(i + 1, imported.get(i + 1), warned.get(i + 1)));
  const marks = [...imported].map(([n, imports]) => bar(n, imports.some((x) => x.violation) ? "target" : ""));
  if (line) marks.push(bar(line, "target"));
  return `<div class="source">${marks.join("")}<div class="gutter">${numbers.join("")}</div><pre><code class="hljs language-${grammar}">${code}</code></pre></div>`;
}

// ---------- extraction warnings ----------

/** @param {Warning} w */
function warningTarget(w) {
  if (w.kind === "unreadable_file") return `${esc(w.target)}; its imports are missing`;
  if (w.kind === "unresolved_import") return `could not resolve ${esc(w.target)}`;
  return w.target ? `target ${esc(w.target)}` : "target not a literal";
}

/** @param {Warning[]} warnings */
export function warningsHtml(warnings) {
  return `<ul class="imports">${warnings.map((w, n) => `<li data-n="${n}">
        <div class="where">${esc(w.file)}:${w.line} <span class="badge flag">${esc(WARNING_LABELS[w.kind] || w.kind)}</span></div>
        <div class="text">${esc(w.text)}</div>
        <div class="target">${warningTarget(w)}</div></li>`).join("")}</ul>`;
}
