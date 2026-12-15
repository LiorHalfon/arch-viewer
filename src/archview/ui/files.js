// The file drawer (V15) on the left, and quick find (V19): both read the package
// tree, which api.js caches per Hide tests setting.

import { treeFor } from "./api.js";
import { flashInView } from "./diagram.js";
import { flatten } from "./find.js";
import { go } from "./navigation.js";
import { applyOptions, saveOptions } from "./options.js";
import { openSource } from "./panel.js";
import { $, fileSuffix, state, toast } from "./state.js";
import { esc } from "./text.js";
import { createFinder } from "./widgets.js";

// ---------- file drawer (V15) ----------

export async function drawTree() {
  if (!state.options.tree || !state.root) return;
  const root = state.root;
  const pkg = state.package;
  let tree;
  try {
    tree = await treeFor(pkg, root);
  } catch (error) {
    $("tree-head").innerHTML = "";
    $("tree-body").innerHTML = `<p class="hint">${esc(error.message)}</p>`;
    return;
  }
  if (root !== state.root || pkg !== state.package) return;
  renderTree(tree);
}

function treeRows(nodes, depth) {
  return nodes.map((node) => {
    const pkg = node.kind === "package";
    const open = pkg && state.expanded.has(node.id);
    const classes = ["row", node.kind, node.abstract && "abstract", node.tangled && "tangled", node.planned && "planned", node.id === state.source && "current"].filter(Boolean).join(" ");
    const twisty = pkg
      ? `<span class="twisty" data-toggle="${esc(node.id)}" role="button" aria-label="${open ? "Collapse" : "Expand"} ${esc(node.name)}">${open ? "▾" : "▸"}</span>`
      : '<span class="twisty"></span>';
    const hint = node.planned ? `${node.id}: planned, not built yet` : pkg ? `open ${node.id}` : `source of ${node.id}`;
    return `<li role="treeitem"${pkg ? ` aria-expanded="${open}"` : ""}>
      <div class="${classes}" style="--depth:${depth}" data-id="${esc(node.id)}" data-kind="${node.kind}"${node.planned ? ' data-plan="add"' : ""} title="${esc(hint)}">${twisty}<span class="sw sw-${pkg ? "pkg" : "mod"}"></span><span class="name">${esc(node.name)}${pkg ? "/" : fileSuffix()}</span></div>
      ${open ? `<ul role="group">${treeRows(node.children, depth + 1)}</ul>` : ""}
    </li>`;
  }).join("");
}

function renderTree(tree) {
  const body = $("tree-body");
  const scroll = body.scrollTop;
  $("tree-head").innerHTML = `<span class="name" title="${esc(tree.id)}">${esc(tree.name)}/</span>`;
  const up = tree.parent
    ? `<li><div class="row up" style="--depth:0" data-up="${esc(tree.parent)}" title="Up to ${esc(tree.parent)} (u)"><span class="twisty"></span><span class="name">..</span></div></li>`
    : "";
  body.innerHTML = tree.children.length || up
    ? `<ul role="tree">${up}${treeRows(tree.children, 0)}</ul>`
    : '<p class="hint">Empty.</p>';
  body.scrollTop = scroll;
  body.onclick = (e) => {
    const toggle = e.target.closest("[data-toggle]");
    if (toggle) {
      const id = toggle.dataset.toggle;
      if (!state.expanded.delete(id)) state.expanded.add(id);
      return renderTree(tree);
    }
    const row = e.target.closest(".row");
    if (!row) return;
    if (row.dataset.up) return go(row.dataset.up);
    if (row.dataset.kind === "package") return go(row.dataset.id);
    return row.dataset.plan ? toast(`${row.dataset.id} is planned; it has no source yet`) : openSource(row.dataset.id);
  };
}

export function toggleTree() {
  state.options.tree = !state.options.tree;
  delete state.held.tree;
  saveOptions();
  applyOptions();
  drawTree();
}

// ---------- quick find (V19) ----------

let finder = null;

async function findEntries() {
  if (state.isWorkspace && !state.package) {
    const members = state.project.packages;
    const trees = await Promise.all(members.map((member) => treeFor(member, null)));
    return trees.flatMap((tree, i) => flatten(tree, members[i]));
  }
  const project = state.view ? state.view.project : state.project.project;
  return flatten(await treeFor(state.package, project), state.package);
}

// Open the level that draws the match and flash it there.
function pickFound(entry) {
  const pkg = entry.member ?? state.package;
  if (entry.id === state.root && pkg === state.package) return;
  if (entry.parent === null) {
    if (!state.isWorkspace) return go(entry.id, null);
    state.pendingFlash = entry.member;
    return go(state.project.project, null);
  }
  if (entry.parent === state.root && pkg === state.package) return flashInView(entry.id);
  state.pendingFlash = entry.id;
  go(entry.parent, pkg);
}

export const openFinder = () => finder.open();

export function bindTreeToggle() {
  $("tree-toggle").onclick = toggleTree;
}

export function bindFinder() {
  finder = createFinder($("stage").parentElement, { load: findEntries, onPick: pickFound });
  $("find").onclick = openFinder;
}
