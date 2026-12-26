import assert from "node:assert/strict";
import { test } from "node:test";

import { JSDOM } from "jsdom";

import { run } from "../../src/archview_hosted/site/waiting.js";

const PAGE = `<title>Reading encode/uvicorn</title>
<div id="waiting" data-repo="encode/uvicorn" data-package="">
  <h1>Reading the imports of encode/uvicorn</h1>
  <div id="waiting-message" role="status"></div>
  <ol id="steps"><li>Found the repo</li><li>Downloaded</li><li>Drawing</li></ol></div>`;

function setup(replies, { pkg = "", hash = "" } = {}) {
  const { document } = new JSDOM(PAGE).window;
  const root = document.getElementById("waiting");
  root.dataset.package = pkg;
  const calls = [];
  const gone = [];
  const env = {
    fetch: async (url, init = {}) => {
      calls.push(`${init.method ?? "GET"} ${url}`);
      const reply = replies.shift();
      if (reply instanceof Error) throw reply;
      const { status = 200, body = {} } = reply;
      return { status, ok: status < 400, json: async () => body };
    },
    sleep: async () => {},
    go: (url) => gone.push(url),
    hash: () => hash,
  };
  return { document, root, calls, gone, env };
}

const visible = (node) => !node.closest("[hidden]");
const headings = (doc) => [...doc.querySelectorAll("h1")].filter(visible).map((h) => h.textContent);

const json = (body, status = 200) => ({ status, body });

test("it asks, asks again after a 404, and opens the map with the hash", async () => {
  const { root, calls, gone, env } = setup([
    json({ state: "waiting" }),
    json({}, 404),
    json({ state: "working", step: "downloaded", files: 3 }),
    json({ state: "ready", address: "/encode/uvicorn", commit: "abc" }),
  ], { hash: "#/uvicorn.protocols" });
  await run(root, env);
  assert.deepEqual(calls, [
    "POST /-/maps/encode/uvicorn",
    "GET /-/maps/encode/uvicorn",
    "POST /-/maps/encode/uvicorn",
    "GET /-/maps/encode/uvicorn",
  ]);
  assert.deepEqual(gone, ["/encode/uvicorn#/uvicorn.protocols"]);
});

test("the steps follow the answers", async () => {
  const { document, root, env } = setup([
    json({ state: "working", step: "drawing", files: 45 }),
    json({ state: "ready", address: "/a/b" }),
  ]);
  await run(root, env);
  const items = [...document.querySelectorAll("#steps li")];
  assert.deepEqual(items.map((li) => li.textContent), ["Found the repo", "Downloaded", "Drawing 45 files"]);
  assert.deepEqual(items.map((li) => li.classList.contains("done")), [true, true, false]);
});

test("a package is asked for, url-encoded", async () => {
  const { root, calls, env } = setup([
    json({ state: "ready", address: "/a/b?package=src%2Fpkg" }),
  ], { pkg: "src/my pkg" });
  await run(root, env);
  assert.deepEqual(calls, ["POST /-/maps/encode/uvicorn?package=src%2Fmy%20pkg"]);
});

test("a network error or a server error while polling keeps it polling", async () => {
  const { root, calls, gone, env } = setup([
    json({ state: "waiting" }),
    new Error("offline"),
    json({}, 503),
    json({ state: "ready", address: "/a/b" }),
  ]);
  await run(root, env);
  assert.equal(calls.length, 4);
  assert.deepEqual(gone, ["/a/b"]);
});

test("a none answer is shown, and its Retry button asks again", async () => {
  const { document, root, calls, gone, env } = setup([
    json({ state: "none", html: '<p>GitHub is not answering right now.</p><button type="button" class="retry">Retry</button>' }),
    json({ state: "ready", address: "/a/b" }),
  ]);
  await run(root, env);
  const message = document.getElementById("waiting-message");
  assert.match(message.textContent, /GitHub is not answering/);
  assert.equal(calls.length, 1);
  assert.deepEqual(gone, []);
  message.querySelector(".retry").click();
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(calls.length, 2);
  assert.equal(calls[1], "POST /-/maps/encode/uvicorn");
  assert.deepEqual(gone, ["/a/b"]);
  assert.equal(message.textContent, "");
});

test("a refused request is said once, with no more asking", async () => {
  const { document, root, calls, gone, env } = setup([
    { status: 403, body: null },
    json({ state: "ready", address: "/a/b" }),
  ]);
  await run(root, env);
  assert.equal(calls.length, 1);
  assert.deepEqual(gone, []);
  const message = document.getElementById("waiting-message");
  assert.match(message.textContent, /did not accept this page's request/);
  assert.equal(message.querySelector("a").getAttribute("href"), "/");
  assert.deepEqual(headings(document), ["This page could not ask for the map"]);
});

test("an answer with no map takes the place of the heading and the steps, until Retry", async () => {
  const { document, root, env } = setup([
    json({ state: "none", html: '<h1>encode/uvicorn</h1><button type="button" class="retry">Retry</button>' }),
    json({ state: "working", step: "found" }),
    json({ state: "ready", address: "/a/b" }),
  ]);
  await run(root, env);
  assert.deepEqual(headings(document), ["encode/uvicorn"]);
  assert.equal(visible(document.getElementById("steps")), false);
  assert.equal(document.title, "encode/uvicorn: no map");
  document.querySelector(".retry").click();
  await new Promise((resolve) => setImmediate(resolve));
  assert.deepEqual(headings(document), ["Reading the imports of encode/uvicorn"]);
  assert.equal(visible(document.getElementById("steps")), true);
  assert.equal(document.title, "Reading encode/uvicorn");
});
