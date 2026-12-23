// What the bars around the diagram say: the header's stats, the Rules button, and the
// notes under the diagram. `scoped` is true inside one package of a workspace, where the
// project's own counts still cover the whole workspace (ADR 0012) and have to say so.

/** @import { ProjectSummary, View, Warning } from "../types" */

import { switchText, switchTitle } from "../lines.js";
import { cycleNote, esc, plural, warningSummary } from "../text.js";

/**
 * @param {Warning[]} warnings
 * @param {boolean} scoped
 */
function warningsButton(warnings, scoped) {
  const title = `Imports the analysis could not resolve or follow${scoped ? " - workspace-wide, not just this package" : ""}`;
  return `<button class="link" id="show-warnings" title="${esc(title)}">⚠ ${scoped ? "workspace: " : ""}${warningSummary(warnings)}</button>`;
}

// After the count of dependencies, in a view that hides some, the button that shows them or
// hides them again: `every` line is shown.
/**
 * @param {View} view
 * @param {boolean} every
 */
function linesButton(view, every) {
  const switched = switchText(view, every);
  return switched ? `, <button class="link plain" id="show-lines" title="${switchTitle(every)}">${switched}</button>` : "";
}

/**
 * @param {View} view
 * @param {Warning[]} warnings
 * @param {boolean} scoped
 * @param {boolean} every
 */
export function statsHtml(view, warnings, scoped, every) {
  const violations = view.edges.filter((e) => e.violation).length;
  return [
    plural(view.nodes.length, "box", "boxes"),
    plural(view.edges.length, "dependency", "dependencies") + linesButton(view, every),
    view.cycles.length ? `<button class="link bad" id="show-cycles" title="List the cycles at this level">${plural(view.cycles.length, "cycle")}</button>` : "no cycles",
    violations && `<span class="bad">${plural(violations, "rule break")}</span>`,
    warnings.length && warningsButton(warnings, scoped),
  ].filter(Boolean).join(" · ");
}

// The Rules button's label and tooltip, and whether it is red.
/**
 * @param {ProjectSummary} project
 * @param {boolean} scoped
 */
export function rulesLabel(project, scoped) {
  const { rules, rules_error: error, failing } = project;
  const prefix = scoped ? "Workspace rules" : "Rules";
  const said = error || `archview check against ${rules}`;
  const title = scoped ? `${said} - counts every package in the workspace, not just this one` : said;
  if (error) return { html: `${prefix} ⚠`, title, bad: true };
  // On a phone's width the count alone says it, so the crumbs keep their room (V22).
  if (failing) return { html: `<span class="wide-only">${prefix}: </span>${failing} failing`, title, bad: true };
  return { html: `${prefix} ✓`, title, bad: false };
}

// A section for the pinned focus, one for the hidden lines when `strip` says what to put in
// it (lines.js's stripText), and one for the cycles at this level, or "".
/**
 * @param {{ label: string } | null} sticky
 * @param {View} view
 * @param {(id: string) => string} short
 * @param {{ words: string, button: string } | null | false} strip
 */
export function notesHtml(sticky, view, short, strip) {
  const focus = sticky ? `<section class="focus-bar">Focus: <strong>${esc(sticky.label)}</strong> <button id="clear-focus">Clear</button></section>` : "";
  const lines = strip ? `<section class="lines-bar"><span id="strip-lines">${strip.words}</span> <button id="strip-switch">${strip.button}</button></section>` : "";
  if (!view.cycles.length) return focus + lines;
  return `${focus}${lines}<section><h2>Cycles at this level</h2><ul>${view.cycles
    .map((c, i) => `<li data-cycle="${i}" title="Highlight">${esc(cycleNote(c, view.edges, short))}</li>`).join("")}</ul></section>`;
}
