// The bars around the diagram (toolbar.js, options.js and the legend in widgets.js), in
// the real page: filters, colours, the legend, the Rules button, the exports, the menus.
import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { CHECKOUT, openViewer, shopAnswers, until } from "./page.mjs";

const page = await openViewer({ options: { zones: true, legend: true }, optionsKey: "archview.options" });
const { rulesButton, stats } = await import("../../src/archkeep/ui/toolbar.js");
const { state } = page;
const saved = () => JSON.parse(page.window.localStorage.getItem("archkeep.options"));
const scheme = (name) => page.click(`#legend [data-scheme="${name}"]`);

test("options saved by an older version, under the project's old name, open their colour scheme", () => {
  assert.equal(state.options.colour, "zone");
  assert.ok(!("zones" in state.options));
  assert.equal(page.find('input[name="colour"][value="zone"]').checked, true);
});

test("the rest", async (t) => {
  beforeEach(async () => {
    Object.assign(page.answers, shopAnswers());
    Object.assign(state, { project: { ...page.answers.project }, isWorkspace: false, package: null });
    await page.start();
    scheme("role");
  });

  // ---------- the header ----------

  await t.test("the stats count cycles and broken rules, and lead to the cycles", async () => {
    await page.visit(`#/${CHECKOUT}`);
    assert.equal(page.text("#stats"), "6 boxes · 10 dependencies · 1 cycle · 1 rule break");
    page.click("#show-cycles");
    assert.equal(page.text("#panel-title h2"), "Cycles at this level");
  });

  await t.test("warnings show in the stats, and say when they count the whole workspace", () => {
    state.project.warnings = [{ kind: "dynamic_import" }];
    stats(state.view);
    assert.match(page.text("#stats"), /⚠ 1 dynamic import$/);
    assert.equal(page.$("show-warnings").title, "Imports the analysis could not resolve or follow");

    Object.assign(state, { isWorkspace: true, package: "shop" });
    stats(state.view);
    assert.match(page.text("#stats"), /⚠ workspace: 1 dynamic import$/);
    assert.match(page.$("show-warnings").title, /workspace-wide, not just this package$/);
  });

  await t.test("the Rules button says how many fail, that all pass, or that the file is wrong", () => {
    const button = page.$("rules");
    const shows = (project) => { Object.assign(state.project, project); rulesButton(); return [page.text(button), button.className, button.title]; };
    assert.deepEqual(shows({ failing: 2 }), ["Rules: 2 failing", "bad", "archkeep check against archkeep.toml"]);
    assert.deepEqual(shows({ failing: 0 }), ["Rules ✓", "", "archkeep check against archkeep.toml"]);
    assert.deepEqual(shows({ rules_error: "no such component" }), ["Rules ⚠", "bad", "no such component"]);
    Object.assign(state, { isWorkspace: true, package: "shop" });
    assert.deepEqual(shows({ rules_error: null, failing: 1 }), ["Workspace rules: 1 failing", "bad",
      "archkeep check against archkeep.toml - counts every package in the workspace, not just this one"]);
    shows({ rules: null });
    assert.equal(button.hidden, true);
  });

  // ---------- options and the legend ----------

  await t.test("the View menu's choices apply, and the browser remembers them", async () => {
    page.find("#opt-legend").checked = false;
    page.fire("#opt-legend", "change");
    assert.equal(page.$("legend").hidden, true);
    assert.equal(saved().legend, false);
    page.find("#opt-legend").checked = true;
    page.fire("#opt-legend", "change");
    assert.equal(page.$("legend").hidden, false);

    page.find('input[name="colour"][value="none"]').checked = true;
    page.fire('input[name="colour"][value="none"]', "change");
    assert.equal(saved().colour, "none");
    assert.ok(!page.box("shop.orders").innerHTML.includes("fill:var("));
  });

  await t.test("a scheme colours the boxes and fills the legend", () => {
    assert.ok(page.box("shop.orders").innerHTML.includes("fill:var(--role-foundation)"));
    scheme("zone");
    assert.ok(page.box("shop.orders").innerHTML.includes("fill:var(--pain)"));
    assert.equal(page.text("#legend .about"), "What are the zones?");
    page.click("#legend .about");
    assert.equal(page.text("#panel-title h2"), "What instability, abstractness and zones mean");
  });

  await t.test("a row of the legend picks out its boxes, and a second click lets go", () => {
    const row = (key) => page.find(`#legend [data-key="${key}"]`);
    page.click(row("foundation"));
    assert.equal(page.text("#notes strong"), "foundations");
    assert.deepEqual(page.lit(), ["analytics", "db", "orders", "payments", "reports"].filter((name) => page.lit().includes(name)));
    assert.ok(page.lit().includes("orders"));
    assert.equal(row("foundation").getAttribute("aria-pressed"), "true");
    page.click(row("foundation"));
    assert.equal(state.sticky, null);

    page.click(row("alone"));  // a class with no boxes picks nothing
    assert.equal(state.sticky, null);

    page.click(row("entry"));
    scheme("instability");  // another scheme has other classes
    assert.equal(state.sticky, null);
  });

  await t.test("the list of lines stays open when the legend is drawn again", () => {
    page.find("#legend details.lines").open = true;
    scheme("zone");
    assert.equal(page.find("#legend details.lines").open, true);
  });

  await t.test("a change of theme reads the colours again and redraws", () => {
    page.media.get("(prefers-color-scheme: dark)").dispatchEvent(new page.window.Event("change"));
    assert.ok(page.box("shop.orders"));
  });

  // ---------- the menus ----------

  await t.test("a click outside an open menu closes it, one inside does not", () => {
    page.$("view-menu").open = true;
    page.click("#view-menu .menu-label");
    assert.equal(page.$("view-menu").open, true);
    page.click("#stats");
    assert.equal(page.$("view-menu").open, false);
  });

  // ---------- export ----------

  const downloads = [];
  page.window.HTMLAnchorElement.prototype.click = function click() {
    if (this.download) downloads.push({ name: this.download, blob: blobs.at(-1) });
  };
  const blobs = [];
  URL.createObjectURL = (blob) => { blobs.push(blob); return "blob:x"; };
  URL.revokeObjectURL = () => {};
  const exportAs = (format) => page.click(`[data-export="${format}"]`);

  await t.test("SVG saves the drawing as it is, in light colours, with its legend", async () => {
    await page.visit("#/shop.orders");
    exportAs("svg");
    const { name, blob } = downloads.pop();
    assert.equal(name, "shop-orders.svg");
    const svg = await blob.text();
    assert.ok(svg.startsWith("<svg") && svg.includes("Colour: role in this view") && !svg.includes("var("));
  });

  await t.test("PNG draws the same SVG at twice its size", async () => {
    const drawn = {};
    globalThis.Image = class { width = 300; height = 200; set src(url) { drawn.url = url; this.onload(); } };
    const ctx = { fillRect: (...r) => { drawn.ground = r; }, scale: (...s) => { drawn.scale = s; }, drawImage() {} };
    page.window.HTMLCanvasElement.prototype.getContext = () => ctx;
    page.window.HTMLCanvasElement.prototype.toBlob = (done) => done("a picture");
    exportAs("png");
    assert.deepEqual(downloads.pop(), { name: "shop.png", blob: "a picture" });
    assert.deepEqual([drawn.ground, drawn.scale, ctx.fillStyle], [[0, 0, 600, 400], [2, 2], "#ffffff"]);
    assert.ok(drawn.url.startsWith("data:image/svg+xml;charset=utf-8,%3Csvg"));
  });

  await t.test("Mermaid and DOT go to the clipboard", async () => {
    const copied = [];
    Object.defineProperty(page.window.navigator, "clipboard", { value: { writeText: async (text) => copied.push(text) }, configurable: true });
    exportAs("mermaid");
    await until(() => page.toast() === "Mermaid copied to the clipboard");
    exportAs("dot");
    await until(() => page.toast() === "DOT copied to the clipboard");
    assert.ok(copied[0].startsWith("%% archkeep") && copied[1].startsWith("digraph"));
  });

  await t.test("without a clipboard they are saved as files", async () => {
    Object.defineProperty(page.window.navigator, "clipboard", { value: undefined, configurable: true });
    exportAs("dot");
    await until(() => downloads.length);
    assert.equal(downloads.pop().name, "shop.dot");
    exportAs("mermaid");
    await until(() => downloads.length);
    assert.equal(downloads.pop().name, "shop.mmd");
  });

  await t.test("an empty level has no picture to export", async () => {
    page.answers["view?root=shop.empty"] = { ...page.answers["view?root=shop"], nodes: [], edges: [] };
    await page.visit("#/shop.empty");
    assert.equal(page.text("#graph"), "Nothing to show at this level.");
    exportAs("svg");
    assert.equal(page.toast(), "Nothing to export at this level");
  });
});
