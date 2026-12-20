// `archview serve --watch`: the viewer asks every two seconds whether the source changed.
import assert from "node:assert/strict";
import { mock, test } from "node:test";

import { openViewer, shopAnswers, until } from "./page.mjs";

mock.timers.enable({ apis: ["setInterval"] });
const answers = shopAnswers();
answers.project.watching = true;
const page = await openViewer({ answers });
const { state } = page;

const poll = async () => {
  const asked = page.requests.filter((r) => r.path === "/api/project").length;
  mock.timers.tick(2000);
  await until(() => page.requests.filter((r) => r.path === "/api/project").length > asked);
  await new Promise((resolve) => setTimeout(resolve, 5));
};

test("nothing new leaves the page alone", async () => {
  const drawn = page.find("#graph svg");
  await poll();
  assert.equal(page.find("#graph svg"), drawn);
  assert.equal(page.toast(), null);
});

test("a change shows the place again, with the panel as it was", async () => {
  page.click(page.box("shop.orders"), { shiftKey: true });
  answers.project = { ...answers.project, generation: 2 };
  await poll();
  await until(() => page.toast());
  assert.equal(page.toast(), "Source changed: view updated");
  assert.equal(page.text("#panel-title h2"), "orders");
});

test("a broken file is told once", async () => {
  answers.project = { ...answers.project, error: "shop/main.py: invalid syntax" };
  await poll();
  assert.equal(page.toast(), "shop/main.py: invalid syntax");
  page.$("toast").hidden = true;
  await poll();
  assert.equal(page.toast(), null);
});

test("a server that stopped is asked again at the next turn", async () => {
  const { project } = answers;
  delete answers.project;
  await poll();
  answers.project = { ...project, error: null, generation: 3 };
  await poll();
  await until(() => state.project.generation === 3);
});
