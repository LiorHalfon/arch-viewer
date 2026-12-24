// Showing one place: load its view, lay it out and draw it, fill the bars around it,
// and put back the zoom and position it had. Also reading the project again (V9), by
// hand or every two seconds while `archview serve --watch` watches the files.

/** @import { ProjectSummary, View } from "./types" */

import { api, loadView } from "./api.js";
import { draw, flashInView, focusOn, layOut, resetButton } from "./diagram.js";
import { drawTree } from "./files.js";
import { crumbs, go, placeKey } from "./navigation.js";
import { closePanel } from "./panel.js";
import { openPlan, planButton } from "./planpanel.js";
import { openMetricsPanel } from "./report.js";
import { fitZoom, frame, homeAt, rememberPlace, setZoom } from "./stage.js";
import { $, parentOf, projectSummary, state, toast } from "./state.js";
import { esc, messageOf, plural } from "./text.js";
import { legend, notes, rulesButton, stats } from "./toolbar.js";

// The view of a place, or null with the reason on the stage.
/**
 * @param {string} root
 * @param {string | null} pkg
 * @returns {Promise<View | null>}
 */
async function viewOf(root, pkg) {
  try {
    return await loadView(root, pkg);
  } catch (error) {
    $("graph").innerHTML = `<p class="hint">${esc(messageOf(error))}</p>`;
    return null;
  }
}

// Makes a place the one on screen. A pinned focus belongs to the place it was pinned in.
/**
 * @param {string} root
 * @param {string | null} pkg
 * @param {View} view
 */
function enter(root, pkg, view) {
  if (state.root !== root || state.package !== pkg) state.sticky = null;
  state.root = root;
  state.package = pkg;
  state.view = view;
  document.title = `${root} · archview`;
}

// The metrics panel stays open across navigation and redraws for the new view; the
// snapshot's note stays too, so its links can show what it talks about, and so does
// the plan, which a change to it shows again. Any other panel closes, unless
// `keepPanel`. Gives what to open again once the view is drawn.
/** @param {boolean} keepPanel */
function keptOpen(keepPanel) {
  const again = [state.metricsPanel && openMetricsPanel, state.planOpen && openPlan].filter((open) => typeof open === "function");
  if (!keepPanel && !again.length && !state.aboutOpen) closePanel();
  return again;
}

// The zoom and position the place had, or fitted; then the focus that is still pinned,
// and the box quick find picked.
/** @param {{ zoom: number, at: { x: number, y: number } } | undefined} place */
function settle(place) {
  setZoom(place ? place.zoom : fitZoom());
  frame(place ? place.at : homeAt());
  if (state.sticky) focusOn(state.sticky.ids, state.sticky);
  if (state.pendingFlash) {
    flashInView(state.pendingFlash);
    state.pendingFlash = null;
  }
}

/**
 * @param {string} root
 * @param {string | null} [pkg]
 * @param {{ keepPanel?: boolean, refit?: boolean }} [options]
 */
export async function show(root, pkg = state.package, { keepPanel = false, refit = false } = {}) {
  const key = placeKey(pkg, root);
  if (refit) state.places.delete(key);
  else rememberPlace();
  const view = await viewOf(root, pkg);
  if (!view) return;
  enter(root, pkg, view);
  crumbs(root);
  stats(view);
  rulesButton();
  planButton();
  const again = keptOpen(keepPanel);
  layOut(view);
  draw(view);
  resetButton();
  notes();
  legend();
  again.forEach((open) => open());
  drawTree();
  /** @type {HTMLButtonElement} */ ($("up")).disabled = !view.parent;
  settle(state.places.get(key));
}

// ---------- reanalysis (V9) ----------

/**
 * @param {ProjectSummary} summary
 * @param {string} message
 */
async function refresh(summary, message) {
  state.project = summary;
  state.isWorkspace = !!summary.workspace;
  state.views.clear();
  state.trees.clear();
  rulesButton();
  let root = state.root;
  let pkg = state.package;
  while (root) {
    try { await loadView(root, pkg); break; } catch {
      root = parentOf(root);
      if (!root) pkg = null;
    }
  }
  root = root || summary.project;
  if (root === state.root && pkg === state.package) {
    await show(root, pkg, { keepPanel: true });
  } else {
    go(root, pkg);
  }
  if (message) toast(message);
}

export async function reanalyze() {
  if (state.snapshot) return;  // a snapshot has no source to read again
  const button = /** @type {HTMLButtonElement} */ ($("reanalyze"));
  button.disabled = true;
  try {
    const summary = /** @type {ProjectSummary} */ (await api("/api/reanalyze", { method: "POST" }));
    await refresh(summary, `Reanalyzed: ${plural(summary.modules, "module")}, ${plural(summary.imports, "import")}`);
  } catch (error) {
    toast(`Reanalyze failed: ${messageOf(error)}`);
  } finally {
    button.disabled = false;
  }
}

export function poll() {
  setInterval(async () => {
    try {
      const summary = /** @type {ProjectSummary} */ (await api("/api/project"));
      if (summary.error && summary.error !== projectSummary().error) toast(summary.error);
      if (summary.generation !== projectSummary().generation) await refresh(summary, "Source changed: view updated");
      else state.project = summary;
    } catch { /* server stopped; try again next tick */ }
  }, 2000);
}
