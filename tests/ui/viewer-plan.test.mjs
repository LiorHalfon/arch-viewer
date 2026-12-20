// The Plan panel (planpanel.js) in the real page: what a plan file has not built yet, and
// boxes and lines added by hand, which live in the link alone.
import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { openViewer, shopAnswers, until } from "./page.mjs";

const page = await openViewer();
const { planButton } = await import("../../src/archview/ui/planpanel.js");
const { state } = page;
const items = (selector) => page.all(selector).map(page.text);
const fill = (form, values) => {
  for (const [name, value] of Object.entries(values)) page.find(`[data-form="${form}"]`).elements[name].value = value;
  page.fire(`[data-form="${form}"]`, "submit");
};
const error = () => (page.find(".plan-error").hidden ? null : page.text(".plan-error"));
const inLink = () => JSON.parse(new URLSearchParams(page.window.location.hash.split("?")[1]).get("plan"));

// The server takes any plan but one that names `refused`.
const VIEW = "view?root=shop";
const answerPlans = () => {
  const plain = globalThis.fetch;
  globalThis.fetch = async (path, options) => {
    const plan = new URL(path, "http://x").searchParams.get("plan");
    if (!plan) return plain(path, options);
    if (plan.includes("refused")) return { ok: false, statusText: "", json: async () => ({ detail: "refused is taken" }) };
    const kind = path.split("?")[0].replace("/api/", "");
    return { ok: true, headers: new Headers({ "content-type": "application/json" }), json: async () => structuredClone(page.answers[kind === "view" ? VIEW : kind === "tree" ? "tree?root=shop" : "check"]) };
  };
};
answerPlans();

beforeEach(async () => {
  Object.assign(page.answers, shopAnswers());
  state.project.plan = null;
  await page.start();
  page.click("#plan-menu");
});

test("the menu opens an empty plan, with what can be added at this level", () => {
  assert.equal(page.$("plan").hidden, true);
  assert.equal(page.text("#panel-title .sub"), "boxes and lines that will be added");
  assert.deepEqual(items("#panel h3"), ["Added here", "Add a box in shop", "Add a line at this level"]);
  assert.match(page.text("#panel-body"), /Nothing yet\./);
  assert.equal(page.all('[name="from"] option').length, 7);
});

test("a box and a line go into the link, and come out again one by one", async () => {
  fill("box", { name: "loyalty", note: "points <earned>" });
  await until(() => page.text("#panel-title .sub") === "1 item added here");
  assert.deepEqual(inLink(), { component: [{ id: "shop.loyalty", note: "points <earned>" }] });
  assert.equal(page.text("#plan"), "Plan · 1");
  assert.equal(page.text(".plan-list li .what"), "box loyalty points <earned>");

  fill("line", { from: "shop.orders", to: "shop.db" });
  await until(() => page.text("#plan") === "Plan · 2");
  assert.deepEqual(items(".plan-list .what"), ["box loyalty points <earned>", "orders → db"]);

  page.click('[data-drop="import"]');
  await until(() => page.text("#plan") === "Plan · 1");
  page.click('[data-drop="component"]');
  await until(() => page.$("plan").hidden);
  assert.equal(page.window.location.hash, "#/shop");
});

test("what cannot be added is refused with its reason", async () => {
  fill("box", { name: " " });
  assert.equal(error(), "Give the box a name");
  fill("box", { name: "refused" });
  await until(() => error() === "refused is taken");
  fill("line", { from: "shop.db", to: "shop.db" });
  assert.equal(error(), "A line needs two different boxes");

  fill("line", { from: "shop.orders", to: "shop.db" });
  await until(() => page.text("#plan") === "Plan · 1");
  fill("line", { from: "shop.orders", to: "shop.db" });
  assert.equal(error(), "That line is in the plan already");
});

test("a line or a removal the server refuses says why, and the plan stays", async () => {
  await page.visit(`#/shop?plan=${encodeURIComponent(JSON.stringify({ component: [{ id: "shop.a" }], import: [{ from: "shop.db", to: "shop.a" }] }))}`);
  await until(() => page.text("#plan") === "Plan · 2");
  const option = page.document.createElement("option");
  option.value = "refused";
  page.find('[name="to"]').append(option);
  fill("line", { from: "shop.orders", to: "refused" });
  await until(() => error() === "refused is taken");

  state.linkPlan.component.push({ id: "refused", note: "" });
  page.click('[data-drop="import"]');
  await until(() => error() === "refused is taken");
  assert.equal(page.text("#plan"), "Plan · 2");
});

test("the link can be copied, and the plan cleared", async () => {
  fill("box", { name: "loyalty" });
  await until(() => page.text("#plan") === "Plan · 1");
  const copied = [];
  Object.defineProperty(page.window.navigator, "clipboard", { value: { writeText: async (text) => copied.push(text) }, configurable: true });
  page.click('[data-act="copy"]');
  await until(() => page.toast());
  assert.equal(page.toast(), "Link copied, with the plan");
  assert.equal(copied[0], page.window.location.href);

  Object.defineProperty(page.window.navigator, "clipboard", { value: undefined, configurable: true });
  page.click('[data-act="copy"]');
  await until(() => /address bar/.test(page.toast()));

  page.click('[data-act="clear"]');
  await until(() => page.$("plan").hidden);
  assert.equal(state.linkPlan, null);
});

test("the rules can be checked with the plan", async () => {
  fill("box", { name: "loyalty" });
  await until(() => page.text("#plan") === "Plan · 1");
  page.click('[data-act="rules"]');
  await until(() => /failing/.test(page.text("#panel-title")));
  assert.equal(page.text("#panel-title h2"), "2 failing problems");
});

test("the header's button opens and closes the panel", async () => {
  fill("box", { name: "loyalty" });
  await until(() => page.text("#plan") === "Plan · 1");
  page.click("#plan");
  assert.equal(page.$("panel").hidden, true);
  page.click("#plan");
  assert.equal(page.text("#panel-title h2"), "Plan");
});

test("a plan file's panel lists what is not built yet", () => {
  state.project.plan = { plan: "plan.toml", components: ["shop.loyalty"], imports: [{ from: "shop.loyalty", to: "shop.db" }], removes: [{ from: "shop.api", to: "shop.db" }] };
  planButton();
  assert.equal(page.$("plan").hidden, false);
  assert.equal(page.text("#plan"), "Plan");
  page.click("#plan");  // open: closes it
  page.click("#plan");
  assert.equal(page.text("#panel h3"), "Not built yet, from plan.toml");
  assert.deepEqual(items(".plan-list .what"), ["box loyalty", "loyalty → db", "api → db removed"]);

  Object.assign(state.project.plan, { components: [], imports: [], removes: [] });
  page.click("#plan");
  page.click("#plan");
  assert.match(page.text("#panel-body"), /All built\./);
});

test("a level with one box has no line to add, and a planned box is marked", async () => {
  const { nodes } = state.view;
  state.view.nodes = [{ ...nodes[0], planned: true }];
  page.click("#plan-menu");
  assert.equal(page.find('[data-form="line"]'), null);
  assert.match(page.text("#panel-body"), /A line needs two boxes at this level\.$|A line needs two boxes at this level\. /);
  state.view.nodes = [{ ...nodes[0], planned: true }, nodes[1]];
  page.click("#plan-menu");
  assert.equal(page.text('[name="from"] option'), "analytics (planned)");
  state.view.nodes = nodes;
});

test("at a workspace's top there is nowhere to add to", () => {
  Object.assign(state, { isWorkspace: true, package: null });
  page.click("#plan-menu");
  assert.match(page.text("#panel-body"), /open a package first/);
  assert.equal(page.find("[data-form]"), null);
  state.isWorkspace = false;
});
