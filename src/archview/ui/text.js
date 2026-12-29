// Wording the viewer's modules share, with no DOM: escaping, plurals and numbers,
// short names inside the project, the zones' names, and the one-line forms of a cycle
// and of the extraction warnings.

/** @import { LineRule, ViewEdge, Warning, Zone } from "./types" */

/** @type {Record<string, string>} */
const ENTITIES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
/** @param {unknown} s */
export const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ENTITIES[c]);
/**
 * @param {number} n
 * @param {string} word
 */
export const plural = (n, word, many = `${word}s`) => `${n} ${n === 1 ? word : many}`;
/** @param {number | null | undefined} v */
export const num = (v) => (v === null || v === undefined ? "–" : Number(v).toFixed(2));

// What follows the last `sep` in `text`, or all of it.
/** @type {(text: string, sep: string) => string} */
const lastPart = (text, sep) => text.split(sep).at(-1) ?? text;

// An id is in the project when it is the project or below it; a third-party
// package's id is not, and keeps its full name everywhere.
/** @type {(id: string, project: string, sep: string) => boolean} */
export const inProject = (id, project, sep) => id === project || id.startsWith(project + sep);
/** @type {(id: string, project: string, sep: string) => string} */
export const shortName = (id, project, sep) => (inProject(id, project, sep) ? lastPart(id, sep) : id);
/** @type {(id: string, project: string, sep: string) => string | null} */
export const parentName = (id, project, sep) => (inProject(id, project, sep) && id.includes(sep) ? id.slice(0, id.lastIndexOf(sep)) : null);

// What a caught error says: an Error's message, or what was thrown, as text.
/** @param {unknown} error */
export const messageOf = (error) => (error instanceof Error ? error.message : String(error));

// "a → b → a" for two boxes, "tangle of 3: a, b, c" for more.
/**
 * @param {string[]} cycle
 * @param {(id: string) => string} short
 */
export function cycleText(cycle, short) {
  const names = cycle.map(short);
  return names.length === 2 ? `${names[0]} → ${names[1]} → ${names[0]}` : `tangle of ${names.length}: ${names.join(", ")}`;
}

// The note under the map for one tangle: "a → b → a" for two boxes, and for more the
// count of lines that go up inside it, in their colours on the map: orange for one that
// breaks a rule too, red for the rest. Such a line leaves from a package of the tangle,
// though in a workspace it can land on a component that a package publishes.
/**
 * @param {string[]} members
 * @param {ViewEdge[]} edges
 * @param {(id: string) => string} short
 */
export function cycleNote(members, edges, short) {
  if (members.length === 2) return cycleText(members, short);
  const inside = new Set(members);
  const up = edges.filter((e) => e.against && inside.has(e.source));
  const lines = up.length === 1 ? "1 line goes up" : `${up.length} lines go up`;
  return `tangle of ${members.length} (${lines}, in ${upColours(up)}): ${members.map(short).join(", ")}`;
}

/** @param {ViewEdge[]} up */
function upColours(up) {
  const orange = up.filter((e) => e.violation).length;
  if (!orange) return "red";
  return orange === up.length ? "orange" : "red or orange";
}

// "indirect, 7 imports lead there", for a rule broken through other code (ADR 0035).
/** @param {number} n */
export const leadThere = (n, word = "import") => `${plural(n, word)} ${n === 1 ? "leads" : "lead"} there`;

// "api leads to db: routes → invoice → session", for the rule a line starts a chain to
// break, or "" for one its imports break themselves.
/**
 * @param {LineRule} rule
 * @param {(id: string) => string} short
 */
export const chainText = (rule, short) => (rule.chain ? `${rule.from} leads to ${rule.to}: ${rule.chain.map(short).join(" → ")}` : "");

/** @type {Record<string, string>} */
export const WARNING_LABELS = { dynamic_import: "dynamic import", unresolved_import: "unresolved import", unreadable_file: "unreadable file" };

// "2 dynamic imports · 1 unresolved import", kinds in name order.
/** @param {Warning[]} warnings */
export function warningSummary(warnings) {
  /** @type {Record<string, number>} */
  const byKind = {};
  warnings.forEach((w) => { byKind[w.kind] = (byKind[w.kind] || 0) + 1; });
  return Object.keys(byKind)
    .sort()
    .map((kind) => plural(byKind[kind], WARNING_LABELS[kind] || kind.replace(/_/g, " ")))
    .join(" · ");
}

/** @type {Record<Zone, string>} */
export const ZONE_NAMES = { main_sequence: "main sequence", pain: "zone of pain", useless: "zone of uselessness", unmeasured: "nothing to measure", isolated: "no dependencies", external: "third-party" };

/** @type {Record<string, string>} */
const GRAMMARS = { py: "python", pyi: "python", ts: "typescript", tsx: "typescript", mts: "typescript", cts: "typescript", js: "javascript", jsx: "javascript", mjs: "javascript", cjs: "javascript" };

// The highlight.js grammar for a file: the one its extension stands for, or the extension
// itself, which highlight.js knows for most languages (go, java, rs, rb). Python without a file.
/** @param {string | null | undefined} file */
export function grammarName(file) {
  const extension = lastPart(String(file || "py"), ".").toLowerCase();
  return GRAMMARS[extension] || extension;
}
