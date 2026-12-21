// The file drawer's HTML: the rows of the level on screen, the packages opened in place
// under it, and the way up. Throughout, `at` says what the drawer shows: `expanded` the
// packages opened in place, `current` the module whose source is in the panel, and
// `suffix` what a file's name ends with.

/** @import { Tree, TreeItem } from "../types" */

/**
 * @typedef {{ expanded: Set<string>, current: string | null, suffix: string }} At
 *   what the drawer shows: see the top of this file
 */

import { esc } from "../text.js";

/** @param {TreeItem} node */
const isPackage = (node) => node.kind === "package";

/**
 * @param {TreeItem} node
 * @param {At} at
 */
const rowClasses = (node, at) => ["row", node.kind, node.abstract && "abstract", node.tangled && "tangled", node.planned && "planned", node.id === at.current && "current"].filter(Boolean).join(" ");

/**
 * @param {TreeItem} node
 * @param {boolean} open
 */
function twisty(node, open) {
  if (!isPackage(node)) return '<span class="twisty"></span>';
  return `<span class="twisty" data-toggle="${esc(node.id)}" role="button" aria-label="${open ? "Collapse" : "Expand"} ${esc(node.name)}">${open ? "▾" : "▸"}</span>`;
}

/** @param {TreeItem} node */
function hint(node) {
  if (node.planned) return `${node.id}: planned, not built yet`;
  return isPackage(node) ? `open ${node.id}` : `source of ${node.id}`;
}

/**
 * @param {TreeItem} node
 * @param {At} at
 */
function label(node, at) {
  const [swatch, end] = isPackage(node) ? ["pkg", "/"] : ["mod", at.suffix];
  return `<span class="sw sw-${swatch}"></span><span class="name">${esc(node.name)}${end}</span>`;
}

/**
 * @param {TreeItem} node
 * @param {number} depth
 * @param {At} at
 */
function treeRow(node, depth, at) {
  const open = isPackage(node) && at.expanded.has(node.id);
  return `<li role="treeitem"${isPackage(node) ? ` aria-expanded="${open}"` : ""}>
      <div class="${rowClasses(node, at)}" style="--depth:${depth}" data-id="${esc(node.id)}" data-kind="${node.kind}"${node.planned ? ' data-plan="add"' : ""} title="${esc(hint(node))}">${twisty(node, open)}${label(node, at)}</div>
      ${open ? `<ul role="group">${treeRows(node.children, depth + 1, at)}</ul>` : ""}
    </li>`;
}

/**
 * @param {TreeItem[]} nodes
 * @param {number} depth
 * @param {At} at
 * @returns {string}
 */
const treeRows = (nodes, depth, at) => nodes.map((node) => treeRow(node, depth, at)).join("");

/** @param {TreeItem} tree */
export const treeHead = (tree) => `<span class="name" title="${esc(tree.id)}">${esc(tree.name)}/</span>`;

/**
 * @param {Tree} tree
 * @param {At} at
 */
export function treeHtml(tree, at) {
  const up = tree.parent
    ? `<li><div class="row up" style="--depth:0" data-up="${esc(tree.parent)}" title="Up to ${esc(tree.parent)} (u)"><span class="twisty"></span><span class="name">..</span></div></li>`
    : "";
  if (!tree.children.length && !up) return '<p class="hint">Empty.</p>';
  return `<ul role="tree">${up}${treeRows(tree.children, 0, at)}</ul>`;
}
