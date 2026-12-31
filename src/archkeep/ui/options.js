// The viewer's options, remembered per browser in localStorage under
// `archkeep.options`: the two filters, whether every line is drawn, the colour scheme,
// the legend, the file drawer and the side panel's width. The viewer writes nothing into
// the repo it analyses. Options saved before the rename to archkeep are still read (ADR 0049).

import { LIGHT, schemeFromOptions } from "./colour.js";
import { panelWidth } from "./resize.js";
import { $, state } from "./state.js";

export function loadOptions() {
  /** @type {Record<string, unknown>} */
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem("archkeep.options") || localStorage.getItem("archview.options") || "{}") || {}; } catch { /* storage unavailable */ }
  const { colour, zones, ...kept } = saved;  // before ADR 0017 `zones` was a checkbox; schemeFromOptions reads it
  Object.assign(state.options, kept, { colour: schemeFromOptions({ colour, zones }) });
}

export function paletteFromCss() {
  const css = getComputedStyle(document.documentElement);
  return Object.fromEntries(Object.keys(LIGHT).map((token) => [token, css.getPropertyValue(token).trim()]));
}

export function saveOptions() {
  const options = { ...state.options, ...state.held };
  try { localStorage.setItem("archkeep.options", JSON.stringify(options)); } catch { /* storage unavailable */ }
}

export function applyOptions() {
  /** @param {string} id */
  const input = (id) => /** @type {HTMLInputElement} */ ($(id));
  input("opt-tests").checked = state.options.tests;
  input("opt-externals").checked = state.options.externals;
  input("opt-lines").checked = state.options.everyLine;
  /** @type {NodeListOf<HTMLInputElement>} */ (document.querySelectorAll('input[name="colour"]')).forEach((r) => { r.checked = r.value === state.options.colour; });
  input("opt-legend").checked = state.options.legend;
  $("legend").hidden = !state.options.legend;
  $("tree").hidden = !state.options.tree;
  $("main").classList.toggle("with-tree", state.options.tree);
  $("tree-toggle").setAttribute("aria-expanded", String(state.options.tree));
  $("tree-toggle").classList.toggle("on", state.options.tree);
  sizePanel(state.options.panel);
}

// The side panel's width, kept with the options; app.css holds it to the same bounds
// when the window shrinks.
/** @param {number} width */
export function sizePanel(width) {
  state.options.panel = panelWidth(width, $("main").clientWidth);
  $("main").style.setProperty("--panel-w", `${state.options.panel}px`);
}
