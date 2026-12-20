import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

// Every selector in app.css, comments dropped, at-rule preludes included.
function selectors() {
  const css = readFileSync(new URL("../../src/archview/ui/app.css", import.meta.url), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
  return [...css.matchAll(/([^{}]+)\{/g)].flatMap((m) => m[1].split(",")).map((s) => s.trim());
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
  const css = readFileSync(new URL("../../src/archview/ui/app.css", import.meta.url), "utf8");
  assert.match(css, /\.graph svg:not\(\.focusing\) \.edge\.quiet:not\(\.selected\),\n\.graph svg\.focusing \.edge\.quiet:not\(\.related\):not\(\.selected\) \{ display: none; \}/);
});
