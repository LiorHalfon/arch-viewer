// The file drawer (V15) on the left, and quick find (V19): both read the package
// tree, which api.js caches per Hide tests setting.

/** @import { Tree } from "./types" */
/** @import { Entry } from "./find.js" */

import { treeFor } from "./api.js";
import { flashInView } from "./diagram.js";
import { flatten } from "./find.js";
import { treeHead, treeHtml } from "./html-builders/tree.js";
import { go } from "./navigation.js";
import { applyOptions, saveOptions } from "./options.js";
import { openSource } from "./panel.js";
import { $, fileSuffix, projectSummary, state, toast } from "./state.js";
import { esc, messageOf } from "./text.js";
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
    $("tree-body").innerHTML = `<p class="hint">${esc(messageOf(error))}</p>`;
    return;
  }
  if (root !== state.root || pkg !== state.package) return;
  renderTree(tree);
}

/** @param {Tree} tree */
function renderTree(tree) {
  const body = $("tree-body");
  const scroll = body.scrollTop;
  $("tree-head").innerHTML = treeHead(tree);
  body.innerHTML = treeHtml(tree, { expanded: state.expanded, current: state.source, suffix: fileSuffix() });
  body.scrollTop = scroll;
  body.onclick = (e) => {
    const target = /** @type {Element} */ (e.target);
    const toggle = /** @type {HTMLElement | null} */ (target.closest("[data-toggle]"));
    if (toggle) {
      const id = /** @type {string} */ (toggle.dataset.toggle);
      if (!state.expanded.delete(id)) state.expanded.add(id);
      return renderTree(tree);
    }
    const row = /** @type {HTMLElement | null} */ (target.closest(".row"));
    if (!row) return;
    if (row.dataset.up) return go(row.dataset.up);
    const id = /** @type {string} */ (row.dataset.id);
    if (row.dataset.kind === "package") return go(id);
    return row.dataset.plan ? toast(`${id} is planned; it has no source yet`) : openSource(id);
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

/** @type {ReturnType<typeof createFinder> | null} */
let finder = null;

async function findEntries() {
  if (state.isWorkspace && !state.package) {
    const members = projectSummary().packages ?? [];
    const trees = await Promise.all(members.map((member) => treeFor(member, null)));
    return trees.flatMap((tree, i) => flatten(tree, members[i]));
  }
  const project = state.view ? state.view.project : projectSummary().project;
  return flatten(await treeFor(state.package, project), state.package);
}

// Open the level that draws the match and flash it there.
/** @param {Entry} entry */
function pickFound(entry) {
  const pkg = entry.member ?? state.package;
  if (entry.id === state.root && pkg === state.package) return;
  if (entry.parent === null) {
    if (!state.isWorkspace) return go(entry.id, null);
    state.pendingFlash = entry.member;
    return go(projectSummary().project, null);
  }
  if (entry.parent === state.root && pkg === state.package) return flashInView(entry.id);
  state.pendingFlash = entry.id;
  go(entry.parent, pkg);
}

export const openFinder = () => finder?.open();

export function bindTreeToggle() {
  $("tree-toggle").onclick = toggleTree;
}

export function bindFinder() {
  finder = createFinder($("stage-wrap"), { load: findEntries, onPick: pickFound });
  $("find").onclick = openFinder;
}
