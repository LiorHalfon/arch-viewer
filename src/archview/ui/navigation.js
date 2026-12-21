// Navigation and the URL hash. The hash names the root on screen: `#/<root>`, or
// `#/<root>?package=<pkg>` once inside a workspace member, and `plan=<json>` while the
// viewer holds a plan of its own (plan.js), so every link carries it. Going somewhere
// sets the hash, and the hash change shows the place; app.js says how to show one
// (onPlace), so this module needs nothing above it. The breadcrumbs live here too.

import { planFromParam, planParam } from "./plan.js";
import { bakedPlace } from "./snapshot.js";
import { $, sep, state } from "./state.js";
import { esc } from "./text.js";

// The key a place's zoom and scroll position are kept under.
export const placeKey = (pkg, root) => `${pkg || ""}|${root}`;

export function hrefFor(root, pkg, plan = state.linkPlan) {
  const query = [pkg && `package=${encodeURIComponent(pkg)}`, planParam(plan) && `plan=${encodeURIComponent(planParam(plan))}`];
  const tail = query.filter(Boolean).join("&");
  return `#/${encodeURIComponent(root)}${tail ? `?${tail}` : ""}`;
}

// The place a hash names, and the plan it carries; an empty hash is the project's top.
export function placeFromHash(hash, project) {
  const [rootPart, ...rest] = hash.replace(/^#\/?/, "").split("?");
  const query = new URLSearchParams(rest.join("?"));
  const root = decodeURIComponent(rootPart || "");
  return { root: root || project, package: root ? query.get("package") : null, plan: planFromParam(query.get("plan")) };
}

// Where the hash points. A static snapshot answers no plan (ADR 0022), so it drops one,
// and a place it has no answer for opens its top.
export function here() {
  const place = placeFromHash(location.hash, state.project.project);
  if (!state.snapshot) return place;
  return bakedPlace({ ...place, plan: null }, state.snapshot.answers, state.project.project);
}

/** @type {(root: string, pkg: string | null) => void} */
let showPlace = () => {};

export function onPlace(show) {
  showPlace = show;
}

export function go(root, pkg = state.package) {
  const target = hrefFor(root, pkg);
  if (location.hash === target) showPlace(root, pkg);
  else location.hash = target;
}

// At the workspace's own top level (no package drilled into yet), every node is a
// sibling package: clicking one enters it rather than drilling within the same model.
export const enterOrOpen = (id) => go(id, state.isWorkspace && !state.package ? id : state.package);

export function crumbs(root) {
  const el = $("crumbs");
  el.innerHTML = "";
  if (state.isWorkspace) {
    if (!state.package) {
      el.insertAdjacentHTML("beforeend", `<span class="here">${esc(state.project.project)}</span>`);
      return;
    }
    const a = document.createElement("a");
    a.textContent = state.project.project;
    a.href = hrefFor(state.project.project, null);
    el.append(a);
    el.insertAdjacentHTML("beforeend", '<span class="sep">/</span>');
  }
  const parts = root.split(sep());
  parts.forEach((part, i) => {
    const id = parts.slice(0, i + 1).join(sep());
    if (i) el.insertAdjacentHTML("beforeend", '<span class="sep">/</span>');
    if (id === root) {
      el.insertAdjacentHTML("beforeend", `<span class="here">${esc(part)}</span>`);
    } else {
      const a = document.createElement("a");
      a.textContent = part;
      a.href = hrefFor(id, state.package);
      el.append(a);
    }
  });
}

export function bindHome() {
  $("home").onclick = (e) => { e.preventDefault(); go(state.project.project, null); };
  $("up").onclick = () => {
    if (!state.view || !state.view.parent) return;
    // Up from a package's own root (ADR 0012) leaves the package, back to the workspace.
    const leavingPackage = state.isWorkspace && state.root === state.package;
    go(state.view.parent, leavingPackage ? null : state.package);
  };
}

export function bindHash() {
  addEventListener("hashchange", () => {
    const place = here();
    state.linkPlan = place.plan;
    showPlace(place.root, place.package);
  });
}
