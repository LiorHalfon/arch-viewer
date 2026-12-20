import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { NARROW } from "../../src/archview/ui/narrow.js";

const CSS = readFileSync(new URL("../../src/archview/ui/app.css", import.meta.url), "utf8");

// Every selector in app.css, comments dropped, at-rule preludes included.
function selectors() {
  const css = CSS.replace(/\/\*[\s\S]*?\*\//g, "");
  return [...css.matchAll(/([^{}]+)\{/g)].flatMap((m) => m[1].split(",")).map((s) => s.trim());
}

// What app.css declares for `selector`, under 760 px (`narrow`) or in the rules for every
// width.
function declared(selector, { narrow = false } = {}) {
  const [wide, phone] = CSS.split(`@media ${NARROW} {`);
  const rule = (narrow ? phone : wide).match(new RegExp(`^\\s*${selector.replaceAll(".", "\\.")} \\{([^}]*)\\}`, "m"));
  return Object.fromEntries((rule?.[1] ?? "").split(";").map((d) => d.split(":").map((part) => part.trim())).filter((d) => d.length === 2));
}

test("the header's rules stay off the hover card's metric bars", () => {
  // The header and the hover card's bars both carry class="bar"; a bare .bar
  // gives each bar the header's padding and flex, and the fill draws 0px tall.
  assert.deepEqual(selectors().filter((s) => /^\.bar(?![\w-])/.test(s)), []);
});

test("only the lines against the flow are red, and a broken rule still wins on the page", () => {
  const all = selectors();
  assert.ok(all.includes(".graph .edge.against .line") && !all.some((s) => s.includes(".edge.cycle")));
  assert.ok(all.indexOf(".graph .edge.violation .line") > all.indexOf(".graph .edge.against .line"));
  assert.ok(all.includes(".ln-against") && !all.includes(".ln-cycle"));
});

test("a quiet line shows only in a focus that holds it, or while its panel is open", () => {
  assert.match(CSS, /\.graph svg:not\(\.focusing\) \.edge\.quiet:not\(\.selected\),\n\.graph svg\.focusing \.edge\.quiet:not\(\.related\):not\(\.selected\) \{ display: none; \}/);
});

test("the header's numbers go at the width where the strip starts to say them", () => {
  assert.ok(CSS.includes(`@media ${NARROW} {\n  .stats { display: none; }`));
});

test("a header too full for one row puts its buttons on a second, and stays one row on a phone", () => {
  assert.equal(declared("header.bar")["flex-wrap"], "wrap");
  assert.equal(declared("header.bar")["justify-content"], "flex-end");  // the second row's end
  // and the buttons break between them, not inside one, when they need more than a row
  assert.equal(declared(".tools")["flex-wrap"], "wrap");
  assert.equal(declared(".tools button, .tools summary, .stats button")["white-space"], "nowrap");
  for (const selector of ["header.bar", ".tools"]) assert.equal(declared(selector, { narrow: true })["flex-wrap"], "nowrap");
});

test("a focus dims the lines outside it, but not the one whose panel is open", () => {
  assert.ok(selectors().includes(".graph svg.focusing .edge:not(.related):not(.selected)"));
  assert.ok(!selectors().includes(".graph svg.focusing .edge:not(.related)"));
});
