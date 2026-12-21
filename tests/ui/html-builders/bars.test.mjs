// The header's stats, the Rules button and the notes under the diagram.
import assert from "node:assert/strict";
import { test } from "node:test";

import { notesHtml, rulesLabel, statsHtml } from "../../../src/archview/ui/html-builders/bars.js";
import { sampleView } from "../support.mjs";

const short = (id) => id.split(".").pop();
const words = (html) => html.replace(/<[^>]*>/g, "");

test("the stats count what is on screen, and what is wrong with it", () => {
  const view = sampleView();
  assert.equal(words(statsHtml(view, [], false)), "3 boxes · 2 dependencies · no cycles");
  view.edges[0].violation = true;
  view.cycles = [["app", "core"]];
  const warnings = [{ kind: "dynamic_import" }];
  assert.equal(words(statsHtml(view, warnings, false)), "3 boxes · 2 dependencies · 1 cycle · 1 rule break · ⚠ 1 dynamic import");
  assert.match(statsHtml(view, warnings, true), /workspace-wide, not just this package">⚠ workspace: 1 dynamic import/);
});

test("the Rules button says how many fail, that all pass, or that the file is wrong", () => {
  const project = { rules: "archview.toml", rules_error: null, failing: 0 };
  const said = (fields, scoped = false) => { const { html, title, bad } = rulesLabel({ ...project, ...fields }, scoped); return [words(html), title, bad]; };
  assert.deepEqual(said({}), ["Rules ✓", "archview check against archview.toml", false]);
  assert.deepEqual(said({ failing: 2 }), ["Rules: 2 failing", "archview check against archview.toml", true]);
  assert.deepEqual(said({ rules_error: "line 3", failing: 2 }), ["Rules ⚠", "line 3", true]);
  assert.deepEqual(said({ failing: 2 }, true), ["Workspace rules: 2 failing", "archview check against archview.toml - counts every package in the workspace, not just this one", true]);
});

test("the notes have a section for the focus, one for the hidden lines and one for the cycles", () => {
  const view = (cycles) => ({ cycles, edges: [] });
  const strip = { words: "2 of 40 dependencies hidden", button: "Show all" };
  assert.equal(notesHtml(null, view([]), short, false), "");
  assert.equal(words(notesHtml({ label: "<cart>" }, view([]), short, null)), "Focus: &lt;cart&gt; Clear");
  assert.equal(words(notesHtml(null, view([]), short, strip)), "2 of 40 dependencies hidden Show all");
  assert.equal(words(notesHtml(null, view([["s.a", "s.b"]]), short, false)), "Cycles at this levela → b → a");
  const all = notesHtml({ label: "x" }, view([["s.a", "s.b"]]), short, strip);
  assert.deepEqual([...all.matchAll(/<section( class="[\w-]+")?/g)].map((m) => m[1]), [' class="focus-bar"', ' class="lines-bar"', undefined]);
});
