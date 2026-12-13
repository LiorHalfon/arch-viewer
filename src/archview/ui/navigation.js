// Navigation and the URL hash. The hash names the root on screen: `#/<root>`, or
// `#/<root>?package=<pkg>` once inside a workspace member. Going somewhere sets the
// hash, and the hash change shows the place; app.js says how to show one (onPlace),
// so this module needs nothing above it. The breadcrumbs live here too.

import { $, sep, state } from "./state.js";
import { esc } from "./text.js";

// The key a place's zoom and scroll position are kept under.
export const placeKey = (pkg, root) => `${pkg || ""}|${root}`;

export const hrefFor = (root, pkg) => `#/${encodeURIComponent(root)}${pkg ? `?package=${encodeURIComponent(pkg)}` : ""}`;

// The place a hash names; an empty hash is the project's top.
export function placeFromHash(hash, project) {
  const [rootPart, query] = hash.replace(/^#\/?/, "").split("?");
  const root = decodeURIComponent(rootPart || "");
  if (!root) return { root: project, package: null };
  return { root, package: new URLSearchParams(query || "").get("package") };
}

export const here = () => placeFromHash(location.hash, state.project.project);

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
  addEventListener("hashchange", () => { const place = here(); showPlace(place.root, place.package); });
}
