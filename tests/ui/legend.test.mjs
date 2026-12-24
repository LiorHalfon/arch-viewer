import assert from "node:assert/strict";
import { test } from "node:test";

import { legendHtml, metricsText } from "../../src/archview/ui/widgets.js";
import { sampleView } from "./support.mjs";

const pressed = (html, attr) => {
  const start = html.indexOf(attr);
  return html.slice(start, html.indexOf(">", start)).includes('aria-pressed="true"');
};

test("the legend lists the scheme's classes with their counts", () => {
  const html = legendHtml(sampleView(), "role", {});
  assert.ok(pressed(html, 'data-scheme="role"'));
  assert.ok(!pressed(html, 'data-scheme="zone"'));
  assert.ok(html.includes('data-key="entry"') && html.includes("entry point"));
  assert.match(html, /data-key="entry"[^]*?<span class="ct">1<\/span>/);
});

test("a class with no boxes is greyed", () => {
  assert.ok(legendHtml(sampleView(), "zone", {}).includes('class="item zero" data-key="useless"'));
});

test("the picked row is pressed", () => {
  const html = legendHtml(sampleView(), "role", { picked: "foundation" });
  assert.ok(pressed(html, 'data-key="foundation"'));
  assert.ok(!pressed(html, 'data-key="entry"'));
});

test("the explanation link shows under Instability and Zone when asked", () => {
  assert.ok(legendHtml(sampleView(), "instability", { explain: true }).includes("What is instability?"));
  assert.ok(legendHtml(sampleView(), "zone", { explain: true }).includes("What are the zones?"));
  assert.ok(!legendHtml(sampleView(), "role", { explain: true }).includes('class="about"'));
  assert.ok(!legendHtml(sampleView(), "zone", {}).includes('class="about"'));
});

test("None shows today's box key and nothing to pick", () => {
  const html = legendHtml(sampleView(), "none", {});
  assert.ok(!html.includes("data-key="));
  assert.ok(html.includes("package") && html.includes("abstract"));
});

test("the metrics panel cites the Wikipedia page in a new tab", () => {
  const html = metricsText(sampleView(), 0.3);
  assert.match(html, /<a href="https:\/\/en\.wikipedia\.org\/wiki\/Software_package_metrics" target="_blank" rel="noopener noreferrer">/);
  assert.ok(html.includes("docs/metrics.md"));
});

test("the metrics panel says abstractness counts public classes, interfaces and functions", () => {
  const html = metricsText(sampleView(), 0.3);
  assert.ok(html.includes("public classes, interfaces and functions"));
  assert.ok(!html.includes("One such class is enough"));
});

test("the metrics panel says the zone of pain asks a question", () => {
  const html = metricsText(sampleView(), 0.3);
  assert.ok(html.includes("does this code change often?"));
  assert.ok(html.includes("leave it alone"));
});

test("the lines key says thicker means more imports", () => {
  assert.ok(legendHtml(sampleView(), "role", {}).includes("thicker: more imports"));
});

test("the legend explains a plan's marks only while the view shows one", () => {
  assert.ok(!legendHtml(sampleView(), "role", {}).includes("will be added"));
  const view = sampleView();
  view.nodes[0].planned = true;
  view.edges[0].removing = true;
  const html = legendHtml(view, "role", {});
  assert.ok(html.includes('<div class="lh">Plan</div>'));
  assert.ok(html.includes("sw-planned") && html.includes("import will be removed"));
  assert.ok(!html.includes("import will be added"));
});

test("a planned line that breaks a rule is keyed as orange, not purple", () => {
  const view = sampleView();
  view.edges[0].planned = true;
  view.edges[0].violation = true;
  const html = legendHtml(view, "role", {});
  assert.ok(html.includes("will be added, breaks a rule"));
  assert.ok(!html.includes("import will be added"));
  view.edges[1].planned = true;
  assert.ok(legendHtml(view, "role", {}).includes("import will be added"));
});

test("the line about a broken rule is left out when there are no rules", () => {
  assert.ok(!legendHtml(sampleView(), "role", { rules: false }).includes("breaks a rule"));
  assert.ok(legendHtml(sampleView(), "role", {}).includes("breaks a rule"));
});

test("the legend names the lines that go up, and no longer calls every cycle line red", () => {
  const html = legendHtml(sampleView(), "role", {});
  assert.match(html, /<span class="ln ln-against"><\/span>goes up, against the flow/);
  assert.ok(!html.includes("ln-cycle") && !html.includes(">in a cycle<"));
});

test("the Plan block promises purple only for a planned line that does not go up", () => {
  const view = sampleView();
  view.edges[1].planned = true;
  view.edges[1].in_cycle = true;
  assert.ok(legendHtml(view, "role", {}).includes("import will be added"));
  view.edges[1].against = true;
  assert.ok(!legendHtml(view, "role", {}).includes("import will be added"));
});
