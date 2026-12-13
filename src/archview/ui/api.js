// Data loading: every request to the local server, or to the snapshot that answers
// for it on a static site (ADR 0022), and the caches of views and package trees.

import { placeKey } from "./navigation.js";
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

// The query a view is asked for with, and cached under: the root, the workspace member,
// and the two filters, each only when set.
export function viewQueryFor(root, pkg, { externals, tests }) {
  const q = new URLSearchParams({ root });
  if (pkg) q.set("package", pkg);
  if (externals) q.set("externals", "true");
  if (tests) q.set("hide_tests", "true");
  return q.toString();
}

export const viewQuery = (root, pkg = state.package) => viewQueryFor(root, pkg, state.options);

export async function loadView(root, pkg = state.package) {
  const key = viewQuery(root, pkg);
  if (!state.views.has(key)) state.views.set(key, await api(`/api/view?${key}`));
  return state.views.get(key);
}

// The tree's query: all of a member's packages and modules when `root` is null.
export function treeQueryFor(root, pkg, hideTests) {
  const q = new URLSearchParams(root ? { root } : {});
  if (pkg) q.set("package", pkg);
  if (hideTests) q.set("hide_tests", "true");
  return q.toString();
}

// The packages and modules under a root (all of a member's when `root` is null),
// cached per Hide tests setting; the file drawer and quick find share it.
export async function treeFor(pkg, root) {
  const key = `${placeKey(pkg, root)}|${state.options.tests}`;
  if (!state.trees.has(key)) state.trees.set(key, await api(`/api/tree?${treeQueryFor(root, pkg, state.options.tests)}`));
  return state.trees.get(key);
}
