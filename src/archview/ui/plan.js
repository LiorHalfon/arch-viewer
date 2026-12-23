// A plan made in the viewer (ADR 0025): boxes and lines that will be added, in the
// plan file's shape, {component: [{id, note}], import: [{from, to}]}. It lives in the
// URL hash and nowhere else: not in localStorage, not in the repo. So a copied link
// carries it, and two tabs or two servers never see each other's. Pure functions; the
// panel that edits it is planpanel.js.

/** @import { View } from "./types" */

/**
 * @typedef {{ id: string, note: string }} PlannedBox
 * @typedef {{ from: string, to: string }} PlannedImport
 * @typedef {{ component: PlannedBox[], import: PlannedImport[] }} Plan
 */

/** @type {() => Plan} */
export const emptyPlan = () => ({ component: [], import: [] });

/** @param {Plan | null} plan */
export const planSize = (plan) => (plan ? plan.component.length + plan.import.length : 0);

// What the URL and the server get: JSON with only the keys that have entries, or ""
// for no plan.
/** @param {Plan | null} plan */
export function planParam(plan) {
  if (!plan || !planSize(plan)) return "";
  /** @type {{ component?: { id: string, note?: string }[], import?: PlannedImport[] }} */
  const out = {};
  if (plan.component.length) out.component = plan.component.map(({ id, note }) => (note ? { id, note } : { id }));
  if (plan.import.length) out.import = plan.import.map(({ from, to }) => ({ from, to }));
  return JSON.stringify(out);
}

/** @param {unknown} v */
const text = (v) => typeof v === "string" && v.trim() !== "";

// The plan a link carries, or null when it carries none or one that cannot be read.
/**
 * @param {string | null} param
 * @returns {Plan | null}
 */
export function planFromParam(param) {
  if (!param) return null;
  /** @type {unknown} */
  let data;
  try { data = JSON.parse(param); } catch { return null; }
  if (!data || typeof data !== "object" || Array.isArray(data)) return null;
  const fields = /** @type {Record<string, unknown>} */ (data);
  /** @param {string} key */
  const list = (key) => (Array.isArray(fields[key]) ? fields[key] : []);
  /** @type {Plan} */
  const plan = {
    component: list("component").filter((c) => c && text(c.id)).map((c) => ({ id: c.id, note: typeof c.note === "string" ? c.note : "" })),
    import: list("import").filter((i) => i && text(i.from) && text(i.to)).map((i) => ({ from: i.from, to: i.to })),
  };
  return planSize(plan) ? plan : null;
}

// The id of a new box named `name` in the package `parent`, or an error to show.
/**
 * @param {string} parent
 * @param {string} name
 * @param {string} sep
 * @returns {{ id: string, error?: undefined } | { error: string, id?: undefined }}
 */
export function childId(parent, name, sep) {
  const clean = name.trim();
  if (!clean) return { error: "Give the box a name" };
  if (clean.includes(sep)) return { error: `A name has no ${sep}; open the package it goes in first` };
  return { id: `${parent}${sep}${clean}` };
}

/**
 * @param {Plan | null} plan
 * @param {string} id
 * @returns {Plan}
 */
export function withComponent(plan, id, note = "") {
  const base = plan || emptyPlan();
  return { ...base, component: [...base.component, { id, note: note.trim() }] };
}

/**
 * @param {Plan | null} plan
 * @param {string} from
 * @param {string} to
 * @returns {Plan}
 */
export function withImport(plan, from, to) {
  const base = plan || emptyPlan();
  return { ...base, import: [...base.import, { from, to }] };
}

// `plan` without one entry; a box goes with the lines that start or end at it.
/**
 * @param {Plan} plan
 * @param {string} kind
 * @param {number} index
 * @returns {Plan}
 */
export function without(plan, kind, index) {
  if (kind === "component") {
    const { id } = plan.component[index];
    return {
      component: plan.component.filter((_, i) => i !== index),
      import: plan.import.filter((i) => i.from !== id && i.to !== id),
    };
  }
  return { ...plan, import: plan.import.filter((_, i) => i !== index) };
}

// Whether a view shows anything a plan adds or removes.
/** @param {View} view */
export function showsPlan(view) {
  return view.nodes.some((n) => n.planned)
    || view.edges.some((e) => e.planned || e.removing || e.imports.some((i) => i.planned || i.removing));
}
