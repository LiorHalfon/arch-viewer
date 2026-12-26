import assert from "node:assert/strict";
import { test } from "node:test";

import { JSDOM } from "jsdom";

import { start } from "../../src/archview_hosted/site/bar.js";

const PAGE = `<body><header class="bar"><div class="place"><a class="brand" id="home">archview</a></div>
  <div class="tools"><button id="about">About</button></div></header></body>`;
const NOW = 1_000_000;
const FACTS = {
  repo: "encode/uvicorn", package: "uvicorn", commit: "0123456789abcdef",
  made: NOW - 7200, checked: NOW - 60, packages: ["uvicorn"],
};

function setup(facts, replies = []) {
  const { document } = new JSDOM(PAGE).window;
  const calls = [];
  const panels = [];
  let reloads = 0;
  const env = {
    facts,
    now: () => NOW,
    sleep: async () => {},
    reload: () => { reloads += 1; },
    openPanel: (title, body) => panels.push({ title, body }),
    fetch: async (url, init = {}) => {
      calls.push(`${init.method ?? "GET"} ${url}`);
      const reply = replies.shift();
      if (reply instanceof Error) throw reply;
      return { status: reply.status ?? 200, json: async () => reply.body ?? {} };
    },
  };
  return { document, calls, panels, env, reloads: () => reloads };
}

test("the header shows the repo, the short commit and the age, with links to GitHub", async () => {
  const { document, env } = setup(FACTS);
  await start(document, env);
  const place = document.querySelector(".place");
  assert.match(place.textContent, /encode\/uvicorn @ 0123456 · 2 hours ago/);
  const links = [...place.querySelectorAll("a")].map((a) => a.getAttribute("href"));
  assert.ok(links.includes("https://github.com/encode/uvicorn"));
  assert.ok(links.includes("https://github.com/encode/uvicorn/tree/0123456789abcdef"));
});

test("one package gets no menu; several get one, with the current marked", async () => {
  const one = setup(FACTS);
  await start(one.document, one.env);
  assert.equal(one.document.getElementById("package-menu"), null);

  const many = setup({ ...FACTS, packages: ["uvicorn", "tests/a b"] });
  await start(many.document, many.env);
  const links = [...many.document.querySelectorAll("#package-menu a")];
  assert.deepEqual(links.map((a) => a.getAttribute("href")),
    ["/encode/uvicorn?package=uvicorn", "/encode/uvicorn?package=tests/a%20b"]);
  assert.equal(links[0].getAttribute("aria-current"), "page");
  assert.equal(links[1].getAttribute("aria-current"), null);
});

test("Run it on your code opens the panel with the words", async () => {
  const { document, panels, env } = setup(FACTS);
  await start(document, env);
  const button = document.querySelector(".tools #run-yours");
  assert.equal(button.textContent, "Run it on your code");
  button.click();
  assert.equal(panels[0].title, "Run it on your code");
  const body = new JSDOM(`<div>${panels[0].body}</div>`).window.document;
  assert.equal(body.querySelectorAll("code")[0].textContent, "uvx arch-viewer .");
  assert.equal(body.querySelectorAll("code")[1].textContent, "archview check");
  assert.match(body.body.textContent, /The same view for private code\. Nothing leaves your machine\./);
  assert.match(body.body.textContent, /also holds the code to rules you write: what each part may import\. It fails when a change, yours or an agent's, breaks one\./);
  const link = body.querySelector("a");
  assert.equal(link.textContent, "See a demo with rules");
  assert.equal(link.getAttribute("href"), "https://liorhalfon.github.io/arch-viewer/");
  assert.ok(!/\u2014|Claude/.test(panels[0].body));
});

test("a fresh map asks for no check", async () => {
  const { document, calls, env } = setup(FACTS);
  await start(document, env);
  assert.deepEqual(calls, []);
});

const OLD = { ...FACTS, checked: NOW - 3601, package: "uvicorn" };

test("an old map is checked, and a new commit offers the newer map", async () => {
  const { document, calls, reloads, env } = setup(OLD, [
    { body: { state: "working" } },
    { body: { state: "ready", address: "/encode/uvicorn", commit: "fffffff" } },
  ]);
  await start(document, env);
  assert.deepEqual(calls, [
    "POST /-/maps/encode/uvicorn?package=uvicorn&check=1",
    "GET /-/maps/encode/uvicorn?package=uvicorn",
  ]);
  const notice = document.querySelector(".site-bar");
  assert.match(notice.textContent, /A newer map is ready\./);
  assert.equal(document.body.firstElementChild, notice);
  assert.equal(reloads(), 0);
  notice.querySelector("button").click();
  assert.equal(notice.querySelector("button").textContent, "Show it");
  assert.equal(reloads(), 1);
});

test("a check at the same commit shows nothing", async () => {
  const { document, env } = setup(OLD, [
    { body: { state: "ready", address: "/encode/uvicorn", commit: FACTS.commit } },
  ]);
  await start(document, env);
  assert.equal(document.querySelector(".site-bar"), null);
});

test("a check that ends none reloads only when the map itself is gone", async () => {
  const gone = setup(OLD, [{ body: { state: "none", html: "x" } }, { status: 404 }]);
  await start(gone.document, gone.env);
  assert.deepEqual(gone.calls.at(-1), "GET /-/map/encode/uvicorn?package=uvicorn");
  assert.equal(gone.reloads(), 1);

  const kept = setup(OLD, [{ body: { state: "none", html: "x" } }, { status: 200 }]);
  await start(kept.document, kept.env);
  assert.equal(kept.reloads(), 0);
  assert.equal(kept.document.querySelector(".site-bar"), null);
});

test("a failing check leaves the page alone", async () => {
  const net = setup(OLD, [new Error("offline")]);
  await start(net.document, net.env);
  assert.equal(net.reloads(), 0);
  const lost = setup(OLD, [{ status: 404 }]);
  await start(lost.document, lost.env);
  assert.equal(lost.reloads(), 0);
});
