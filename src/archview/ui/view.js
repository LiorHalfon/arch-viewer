// Showing one place: load its view, lay it out and draw it, fill the bars around it,
// and put back the zoom and position it had. Also reading the project again (V9), by
// hand or every two seconds while `archview serve --watch` watches the files.

import { api, loadView } from "./api.js";
import { draw, flashInView, focusOn, layOut, resetButton } from "./diagram.js";
import { drawTree } from "./files.js";
import { crumbs, go, placeKey } from "./navigation.js";
import { closePanel } from "./panel.js";
import { openPlan, planButton } from "./planpanel.js";
import { openMetricsPanel } from "./report.js";
import { fitZoom, frame, homeAt, rememberPlace, setZoom } from "./stage.js";
import { $, parentOf, state, toast } from "./state.js";
import { esc, plural } from "./text.js";
import { legend, notes, rulesButton, stats } from "./toolbar.js";

export async function show(root, pkg = state.package, { keepPanel = false, refit = false } = {}) {
  const key = placeKey(pkg, root);
  if (refit) state.places.delete(key);
  else rememberPlace();
  let view;
  try {
    view = await loadView(root, pkg);
  } catch (error) {
    $("graph").innerHTML = `<p class="hint">${esc(error.message)}</p>`;
    return;
  }
  if (state.root !== root || state.package !== pkg) state.sticky = null;
  state.root = root;
  state.package = pkg;
  state.view = view;
  document.title = `${root} · archview`;
  crumbs(root);
  stats(view);
  rulesButton();
  planButton();
  // The metrics panel stays open across navigation and redraws for the new view; the
  // snapshot's note stays too, so its links can show what it talks about, and so does
  // the plan, which a change to it shows again.
  const metricsOpen = !!state.metricsPanel;
  const planOpen = state.planOpen;
  if (!keepPanel && !metricsOpen && !state.aboutOpen && !planOpen) closePanel();
  layOut(view);
  draw(view);
  resetButton();
  notes();
  legend();
  if (metricsOpen) openMetricsPanel();
  if (planOpen) openPlan();
  drawTree();
  const place = state.places.get(key);
  setZoom(place ? place.zoom : fitZoom());
  frame(place ? place.at : homeAt());
  $("up").disabled = !view.parent;
  if (state.sticky) focusOn(state.sticky.ids, state.sticky);
  if (state.pendingFlash) {
    flashInView(state.pendingFlash);
    state.pendingFlash = null;
  }
}

// ---------- reanalysis (V9) ----------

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
  const button = $("reanalyze");
  button.disabled = true;
  try {
    const summary = await api("/api/reanalyze", { method: "POST" });
    await refresh(summary, `Reanalyzed: ${plural(summary.modules, "module")}, ${plural(summary.imports, "import")}`);
  } catch (error) {
    toast(`Reanalyze failed: ${error.message}`);
  } finally {
    button.disabled = false;
  }
}

export function poll() {
  setInterval(async () => {
    try {
      const summary = await api("/api/project");
      if (summary.error && summary.error !== state.project.error) toast(summary.error);
      if (summary.generation !== state.project.generation) await refresh(summary, "Source changed: view updated");
      else state.project = summary;
    } catch { /* server stopped; try again next tick */ }
  }, 2000);
}
