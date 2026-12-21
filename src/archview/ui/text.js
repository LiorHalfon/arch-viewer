// Wording the viewer's modules share, with no DOM: escaping, plurals and numbers,
// short names inside the project, the zones' names, and the one-line forms of a cycle
// and of the extraction warnings.

export const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
export const plural = (n, word, many = `${word}s`) => `${n} ${n === 1 ? word : many}`;
export const num = (v) => (v === null || v === undefined ? "–" : Number(v).toFixed(2));

// An id is in the project when it is the project or below it; a third-party
// package's id is not, and keeps its full name everywhere.
export const inProject = (id, project, sep) => id === project || id.startsWith(project + sep);
export const shortName = (id, project, sep) => (inProject(id, project, sep) ? id.split(sep).pop() : id);
export const parentName = (id, project, sep) => (inProject(id, project, sep) && id.includes(sep) ? id.slice(0, id.lastIndexOf(sep)) : null);

// "a → b → a" for two boxes, "tangle of 3: a, b, c" for more.
export function cycleText(cycle, short) {
  const names = cycle.map(short);
  return names.length === 2 ? `${names[0]} → ${names[1]} → ${names[0]}` : `tangle of ${names.length}: ${names.join(", ")}`;
}

// The note under the map for one tangle: "a → b → a" for two boxes, and for more the
// count of lines that go up inside it, in their colours on the map: orange for one that
// breaks a rule too, red for the rest. Such a line leaves from a package of the tangle,
// though in a workspace it can land on a component that a package publishes.
export function cycleNote(members, edges, short) {
  if (members.length === 2) return cycleText(members, short);
  const inside = new Set(members);
  const up = edges.filter((e) => e.against && inside.has(e.source));
  const lines = up.length === 1 ? "1 line goes up" : `${up.length} lines go up`;
  return `tangle of ${members.length} (${lines}, in ${upColours(up)}): ${members.map(short).join(", ")}`;
}

function upColours(up) {
  const orange = up.filter((e) => e.violation).length;
  if (!orange) return "red";
  return orange === up.length ? "orange" : "red or orange";
}

// "indirect, 7 imports lead there", for a rule broken through other code (ADR 0035).
export const leadThere = (n, word = "import") => `${plural(n, word)} ${n === 1 ? "leads" : "lead"} there`;

// "api leads to db: routes → invoice → session", for the rule a line starts a chain to
// break, or "" for one its imports break themselves.
export const chainText = (rule, short) => (rule.chain ? `${rule.from} leads to ${rule.to}: ${rule.chain.map(short).join(" → ")}` : "");

export const WARNING_LABELS = { dynamic_import: "dynamic import", unresolved_import: "unresolved import", unreadable_file: "unreadable file" };

// "2 dynamic imports · 1 unresolved import", kinds in name order.
export function warningSummary(warnings) {
  const byKind = {};
  warnings.forEach((w) => { byKind[w.kind] = (byKind[w.kind] || 0) + 1; });
  return Object.keys(byKind)
    .sort()
    .map((kind) => plural(byKind[kind], WARNING_LABELS[kind] || kind.replace(/_/g, " ")))
    .join(" · ");
}

export const ZONE_NAMES = { main_sequence: "main sequence", pain: "zone of pain", useless: "zone of uselessness", isolated: "no dependencies", external: "third-party" };

const GRAMMARS = { ts: "typescript", tsx: "typescript", mts: "typescript", cts: "typescript", js: "javascript", jsx: "javascript", mjs: "javascript", cjs: "javascript" };

// The highlight.js grammar a file's extension asks for; Python unless it names another.
export const grammarName = (file) => GRAMMARS[String(file || "").split(".").pop().toLowerCase()] || "python";
