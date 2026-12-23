// The Plan panel (ADR 0025): what the plan file given to `archview serve --plan` has
// not built yet, and boxes and lines added here by hand. What is added here goes into
// the URL hash only (plan.js), so a copied link carries it and a reload keeps it;
// nothing is written to localStorage or to the repo. Each change is checked by the
// server first, so a box or line it cannot place is refused here with its reason.

/** @import { PlanSummary, View, ViewNode } from "./types" */
/** @import { Plan } from "./plan.js" */

import { api, viewQueryFor } from "./api.js";
import { hrefFor, placeKey } from "./navigation.js";
import { openPanel } from "./panel.js";
import { childId, planSize, withComponent, withImport, without } from "./plan.js";
import { openRules } from "./report.js";
import { $, $$, projectSummary, sep, short, shownRoot, shownView, state, toast } from "./state.js";
import { esc, messageOf, plural } from "./text.js";

// The header button shows while a plan is on (from --plan or the link), counting what
// the link's plan holds; View → Plan… opens the panel at any time. A static snapshot
// answers no plan, so it has neither.
export function planButton() {
  const button = $("plan");
  const added = planSize(state.linkPlan);
  button.hidden = !!state.snapshot || !(added || projectSummary().plan);
  button.textContent = added ? `Plan · ${added}` : "Plan";
  $("plan-menu").hidden = !!state.snapshot;
}

/** @param {PlanSummary | undefined} plan */
function fileSection(plan) {
  if (!plan) return "";
  const items = [
    ...plan.components.map((id) => `<li><span class="what">box <b>${esc(short(id))}</b></span></li>`),
    ...plan.imports.map((i) => `<li><span class="what">${esc(short(i.from))} → ${esc(short(i.to))}</span></li>`),
    ...plan.removes.map((r) => `<li><span class="what"><s>${esc(short(r.from))} → ${esc(short(r.to))}</s> <small>removed</small></span></li>`),
  ];
  const body = items.length ? `<ul class="plan-list">${items.join("")}</ul>` : '<p class="hint">All built.</p>';
  return `<h3>Not built yet, from ${esc(plan.plan)}</h3>${body}`;
}

/** @param {Plan | null} plan */
function linkSection(plan) {
  if (!plan || !planSize(plan)) return '<h3>Added here</h3><p class="hint">Nothing yet.</p>';
  /** @type {(kind: string, i: number) => string} */
  const remove = (kind, i) => `<button type="button" data-drop="${kind}" data-i="${i}" title="Take it out of the plan">Remove</button>`;
  const items = [
    ...plan.component.map((c, i) => `<li><span class="what">box <b>${esc(short(c.id))}</b>${c.note ? ` <small>${esc(c.note)}</small>` : ""}</span>${remove("component", i)}</li>`),
    ...plan.import.map((l, i) => `<li><span class="what">${esc(short(l.from))} → ${esc(short(l.to))}</span>${remove("import", i)}</li>`),
  ];
  return `<h3>Added here</h3><ul class="plan-list">${items.join("")}</ul>
    <div class="actions"><button type="button" data-act="copy">Copy link</button><button type="button" data-act="clear">Clear what was added here</button></div>`;
}

/** @param {View} view */
function forms(view) {
  const boxes = view.nodes.filter((n) => n.kind !== "external");
  /** @param {ViewNode} n */
  const option = (n) => `<option value="${esc(n.id)}">${esc(n.name)}${n.planned ? " (planned)" : ""}</option>`;
  const lines = boxes.length > 1
    ? `<form class="plan-form" data-form="line">
        <label>From<select name="from">${boxes.map(option).join("")}</select></label>
        <label>To<select name="to">${view.nodes.map(option).join("")}</select></label>
        <button type="submit">Add line</button>
      </form>`
    : '<p class="hint">A line needs two boxes at this level.</p>';
  const root = shownRoot();
  return `<h3>Add a box in ${esc(short(root) || root)}</h3>
    <form class="plan-form" data-form="box">
      <label>Name<input name="name" autocomplete="off" spellcheck="false" placeholder="billing"></label>
      <label>Note (optional)<input name="note" autocomplete="off" placeholder="what it is for"></label>
      <button type="submit">Add box</button>
    </form>
    <h3>Add a line at this level</h3>${lines}`;
}

// Ask the server for the view with `candidate`: the plan is used only if it can be.
/**
 * @param {Plan | null} candidate
 * @returns {Promise<string | null>}
 */
async function apply(candidate) {
  const root = shownRoot();
  const plan = planSize(candidate) ? candidate : null;
  if (plan) {
    try {
      await api(`/api/view?${viewQueryFor(root, state.package, state.options, plan)}`);
    } catch (error) {
      return messageOf(error);
    }
  }
  state.linkPlan = plan;
  state.planOpen = true;
  state.places.delete(placeKey(state.package, root));  // the layout changed: fit it again
  location.hash = hrefFor(root, state.package, plan);  // the hash change shows it
  return null;
}

export function openPlan() {
  const inWorkspaceTop = state.isWorkspace && !state.package;
  const fromFile = projectSummary().plan;
  const counted = planSize(state.linkPlan);
  const body = openPanel(
    `<h2>Plan</h2><div class="sub">${counted ? `${plural(counted, "item")} added here` : "boxes and lines that will be added"}</div>`,
    `<p class="hint">Purple boxes and dashed lines are planned; faded, struck-through lines will be removed. A planned line that breaks a rule is orange, and one that only closes a loop is red. What you add here lives only in this page's link: copy the link to share it. Nothing is written to the repo or kept in the browser.</p>
     ${fileSection(fromFile)}
     ${inWorkspaceTop ? '<p class="hint">A plan works inside one package: open a package first.</p>' : linkSection(state.linkPlan) + forms(shownView())}
     <p class="plan-error" role="alert" hidden></p>
     <div class="actions"><button type="button" data-act="rules">Check the rules with this plan</button></div>`,
  );
  state.planOpen = true;
  /** @param {string} message */
  const fail = (message) => {
    const el = /** @type {HTMLElement} */ (body.querySelector(".plan-error"));
    el.textContent = message;
    el.hidden = false;
  };
  $$("[data-drop]", body).forEach((b) => {
    b.onclick = async () => {
      if (!state.linkPlan) return;
      const error = await apply(without(state.linkPlan, /** @type {string} */ (b.dataset.drop), Number(b.dataset.i)));
      if (error) fail(error);
    };
  });
  const box = /** @type {HTMLFormElement & { elements: { name: HTMLInputElement, note: HTMLInputElement } } | null} */ (
    body.querySelector('[data-form="box"]')
  );
  if (box) {
    box.onsubmit = async (e) => {
      e.preventDefault();
      const named = childId(shownRoot(), box.elements.name.value, sep());
      if (named.id === undefined) return fail(named.error);
      const error = await apply(withComponent(state.linkPlan, named.id, box.elements.note.value));
      if (error) fail(error);
    };
  }
  const line = /** @type {HTMLFormElement & { elements: { from: HTMLSelectElement, to: HTMLSelectElement } } | null} */ (
    body.querySelector('[data-form="line"]')
  );
  if (line) {
    line.onsubmit = async (e) => {
      e.preventDefault();
      const { from, to } = line.elements;
      if (from.value === to.value) return fail("A line needs two different boxes");
      if (state.linkPlan?.import.some((i) => i.from === from.value && i.to === to.value)) return fail("That line is in the plan already");
      const error = await apply(withImport(state.linkPlan, from.value, to.value));
      if (error) fail(error);
    };
  }
  /** @type {Record<string, () => void>} */
  const actions = {
    rules: openRules,
    copy: async () => {
      try { await navigator.clipboard.writeText(location.href); toast("Link copied, with the plan"); } catch { toast("Copy the address bar's link: it holds the plan"); }
    },
    clear: async () => { await apply(null); },
  };
  $$("[data-act]", body).forEach((b) => { b.onclick = actions[/** @type {string} */ (b.dataset.act)]; });
}

export function bindPlan() {
  $("plan").onclick = () => (state.planOpen ? $("panel-close").click() : openPlan());
  $("plan-menu").onclick = () => { /** @type {HTMLDetailsElement} */ ($("view-menu")).open = false; openPlan(); };
}
