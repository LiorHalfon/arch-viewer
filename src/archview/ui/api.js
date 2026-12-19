// Data loading: every request to the local server, or to the snapshot that answers
// for it on a static site (ADR 0022), and the caches of views and package trees.

import { placeKey } from "./navigation.js";
import { planParam } from "./plan.js";
import { answerFrom } from "./snapshot.js";
import { state } from "./state.js";

export async function api(path, options) {
  if (state.snapshot) return answerFrom(state.snapshot.answers, path);
  const response = await fetch(path, options);
  if (!response.ok) {
    let detail = response.statusText;
    try { detail = (await response.json()).detail || detail; } catch { /* not JSON */ }
    throw new Error(detail);
  }
  return response.headers.get("content-type")?.includes("json") ? response.json() : response.text();
}

// A page built by server/snapshot.py names its snapshot in a meta tag; the live server's
// page has none, so this is null there.
export async function loadSnapshot() {
  const meta = document.querySelector('meta[name="archview-snapshot"]');
  if (!meta) return null;
  const response = await fetch(meta.content);
  if (!response.ok) throw new Error(`${meta.content}: ${response.statusText}`);
  return response.json();
}

// A source answer's text. A saved map may leave it out (`text` is null) and name the
// address its files can be read from instead, so none of a repo's text is stored.
export async function sourceText(source) {
  if (source.text !== null) return source.text;
  const url = state.snapshot.raw + source.file.split("/").map(encodeURIComponent).join("/");
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${url}: ${response.statusText}`);
  return response.text();
}

// The query a view is asked for with, and cached under: the root, the workspace member,
// the two filters and the viewer's own plan, each only when set.
export function viewQueryFor(root, pkg, { externals, tests }, plan = null) {
  const q = new URLSearchParams({ root });
  if (pkg) q.set("package", pkg);
  if (externals) q.set("externals", "true");
  if (tests) q.set("hide_tests", "true");
  if (planParam(plan)) q.set("plan", planParam(plan));
  return q.toString();
}

export const viewQuery = (root, pkg = state.package) => viewQueryFor(root, pkg, state.options, state.linkPlan);

// `?plan=...` for the other requests that answer for code plus the viewer's plan, or "".
export const planQuery = (prefix = "?") => (planParam(state.linkPlan) ? `${prefix}${new URLSearchParams({ plan: planParam(state.linkPlan) })}` : "");

export async function loadView(root, pkg = state.package) {
  const key = viewQuery(root, pkg);
  if (!state.views.has(key)) state.views.set(key, await api(`/api/view?${key}`));
  return state.views.get(key);
}

// The tree's query: all of a member's packages and modules when `root` is null.
export function treeQueryFor(root, pkg, hideTests, plan = null) {
  const q = new URLSearchParams(root ? { root } : {});
  if (pkg) q.set("package", pkg);
  if (hideTests) q.set("hide_tests", "true");
  if (planParam(plan)) q.set("plan", planParam(plan));
  return q.toString();
}

// The packages and modules under a root (all of a member's when `root` is null),
// cached per Hide tests setting and plan; the file drawer and quick find share it.
export async function treeFor(pkg, root) {
  const query = treeQueryFor(root, pkg, state.options.tests, state.linkPlan);
  const key = `${placeKey(pkg, root)}|${query}`;
  if (!state.trees.has(key)) state.trees.set(key, await api(`/api/tree?${query}`));
  return state.trees.get(key);
}
