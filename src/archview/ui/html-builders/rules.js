// The HTML of `archview check`'s report: every problem with its imports, for one project,
// for the rules files inside it, and for a workspace's packages and the rules between them
// (ADR 0012). Throughout, `page` holds `short`, which names a component, and `lists`, every
// list of imports written so far: a list's data-p is its place there.

/** @import { ModelImport, Problem, Report, WorkspaceReport } from "../types" */

/** @typedef {{ short: (id: string) => string, lists: ModelImport[][] }} Page  see the top of this file */

import { importItems } from "./source.js";
import { cycleText, esc, leadThere, plural } from "../text.js";

const SHOWN = 20;  // imports of one problem
const NONE = '<p class="hint">No problems.</p>';

// ---------- one problem ----------

/**
 * @param {ModelImport[]} imports
 * @param {Page} page
 */
function importList(imports, page) {
  if (!imports.length) return "";
  return `<ul class="imports" data-p="${page.lists.push(imports) - 1}">${importItems(imports.slice(0, SHOWN), true)}</ul>`;
}

// A rule broken through other code (ADR 0035): the first chain step by step, then the
// imports that start the others.
/**
 * @param {ModelImport[][]} chains
 * @param {Page} page
 */
function chainLists([first, ...others], page) {
  const steps = importList(first, page);
  if (!others.length) return steps;
  return `${steps}<div class="sub">${esc(leadThere(others.length, "more import"))}</div>${importList(others.map((c) => c[0]), page)}`;
}

/** @param {Problem} problem */
function status(problem) {
  if (problem.fails) return "";
  return problem.baselined ? " (known)" : " (reported only)";
}

/** @param {Problem} problem */
function extent(problem) {
  const found = problem.chains ? `indirect, ${leadThere(problem.count)}` : plural(problem.count, problem.kind === "cycle" ? "edge" : "import");
  return `${found}${problem.baselined ? ` · ${problem.baselined} in the baseline` : ""}`;
}

/**
 * @param {Problem} problem
 * @param {Page} page
 */
function problemCard(problem, page) {
  const what = problem.kind === "cycle" ? cycleText(problem.components, page.short) : problem.components.join(" → ");
  return `<div class="problem ${problem.fails ? "" : "known"}">
      <div class="head">${esc(problem.kind.replace("_", " "))}: ${esc(what)}${status(problem)}</div>
      <div class="sub">${esc(problem.rule)} · ${extent(problem)}</div>
      ${problem.reason ? `<div class="reason"><b>Why:</b> ${esc(problem.reason)}</div>` : ""}
      <div class="hint">${esc(problem.hint)}</div>
      ${problem.chains ? chainLists(problem.chains, page) : importList(problem.imports, page)}
    </div>`;
}

// ---------- one report ----------

/** @param {Report} report */
const scopesOf = (report) => report.scopes || [];

/**
 * @param {Report} report
 * @returns {number}
 */
const failingIn = (report) => report.problems.filter((p) => p.fails).length
  + scopesOf(report).reduce((n, scope) => n + failingIn(scope), 0);

/**
 * @param {string} title
 * @param {string[]} items
 */
const listed = (title, items) => (items.length ? `<h3>${title}</h3><ul class="links">${items.map((text) => `<li>${text}</li>`).join("")}</ul>` : "");

// What fails first, then what is only reported; `empty` when there is neither.
/**
 * @param {Report} report
 * @param {string} empty
 * @param {Page} page
 */
function section(report, empty, page) {
  const problems = [...report.problems.filter((p) => p.fails), ...report.problems.filter((p) => !p.fails)];
  return (problems.map((p) => problemCard(p, page)).join("") || empty)
    + listed("Allowed but unused", report.unused_allowances.map((u) => `${esc(u.from)} → ${esc(u.to)}`))
    + listed("Warnings", report.warnings.map((w) => esc(w.message)));
}

/** @param {Report} report */
const components = (report) => plural(report.components.length, "component");

/**
 * @param {Report} report
 * @param {Page} page
 */
const scopeSections = (report, page) => scopesOf(report).map((scope) => `<h3 class="group">${esc(scope.project)}</h3><div class="sub">${esc(scope.rules)} · ${components(scope)}</div>${section(scope, NONE, page)}`).join("");

/**
 * @param {Report & { package: string }} report
 * @param {Page} page
 */
const packageSection = (report, page) => `<h3 class="group">${esc(report.package)}</h3><div class="sub">${components(report)}</div>${section(report, NONE, page)}${scopeSections(report, page)}`;

// ---------- the whole report ----------

/**
 * @param {Report} report
 * @param {Page} page
 */
function projectHtml(report, page) {
  const empty = scopesOf(report).length ? "" : NONE;
  return { failing: failingIn(report), counted: components(report), body: section(report, empty, page) + scopeSections(report, page) };
}

/**
 * @param {WorkspaceReport} report
 * @param {Page} page
 */
function workspaceHtml({ between, packages }, page) {
  return {
    failing: [between, ...packages].reduce((n, report) => n + failingIn(report), 0),
    counted: plural(between.components.length, "package"),
    body: `<h3 class="group">Between packages</h3>${section(between, NONE, page)}${packages.map((p) => packageSection(p, page)).join("")}`,
  };
}

// The panel's title and body, and the lists of imports its rows come from. At a
// workspace's top the report has the rules `between` packages; anywhere else it is one
// project's. `rules` is the rules file's name.
/**
 * @param {Report | WorkspaceReport} report
 * @param {string | null} rules
 * @param {(id: string) => string} short
 */
export function rulesHtml(report, rules, short) {
  /** @type {Page} */
  const page = { short, lists: [] };
  const { failing, counted, body } = "between" in report ? workspaceHtml(report, page) : projectHtml(report, page);
  const title = `<h2>${failing ? plural(failing, "failing problem") : "Rules pass"}</h2><div class="sub">${esc(rules)} · ${counted}</div>`;
  return { title, body, lists: page.lists };
}
