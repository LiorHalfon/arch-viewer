// The two scripts as the page loads them: module-level code, on a jsdom page.
import assert from "node:assert/strict";
import { test } from "node:test";

import { JSDOM } from "jsdom";

const SITE = "../../src/archview_hosted/site/";
const tick = () => new Promise((resolve) => setImmediate(resolve));

async function until(what) {
  for (let n = 0; n < 200 && !what(); n++) await tick();
  assert.ok(what(), "still waiting");
}

// Runs `body` with the page's globals in place, then puts Node's back.
async function onPage(html, globals, body) {
  const { window } = new JSDOM(html);
  const saved = Object.fromEntries(Object.keys(globals).map((k) => [k, globalThis[k]]));
  const all = { document: window.document, ...globals };
  for (const [name, value] of Object.entries(all)) Object.defineProperty(globalThis, name, { value, configurable: true, writable: true });
  try {
    await body(window.document);
  } finally {
    for (const name of Object.keys(all)) {
      if (name in saved && saved[name] !== undefined) globalThis[name] = saved[name];
      else delete globalThis[name];
    }
  }
}

const NOW = Math.floor(Date.now() / 1000);
const facts = (extra) => JSON.stringify({
  repo: "encode/uvicorn", package: "uvicorn", commit: "0123456789abcdef",
  made: NOW - 100, checked: NOW - 7200, packages: ["uvicorn"], ...extra,
});
const VIEWER = (content) => `<head><meta name="archview-hosted" content='${content}'></head>
  <body><header class="bar"><div class="place"></div><div class="tools"></div></header></body>`;

test("site.js adds the header and checks, and a panel that cannot load costs only its button", async () => {
  const calls = [];
  const reply = { status: 200, json: async () => ({ state: "ready", commit: "fffffffffff" }) };
  const fetchStub = async (url, init = {}) => { calls.push(`${init.method ?? "GET"} ${url}`); return reply; };
  await onPage(VIEWER(facts()), { fetch: fetchStub, location: { reload() {} } }, async (document) => {
    await import(`${SITE}site.js?header`);
    await until(() => document.querySelector(".site-bar"));
    assert.match(document.querySelector(".place").textContent, /encode\/uvicorn @ 0123456/);
    assert.match(document.querySelector(".site-bar").textContent, /A newer map is ready\./);
    assert.deepEqual(calls, ["POST /-/maps/encode/uvicorn?package=uvicorn&check=1"]);
    // "/-/ui/panel.js" does not exist in Node: the import fails and the click is harmless.
    document.getElementById("run-yours").click();
    await tick();
    assert.ok(document.querySelector(".place"));
  });
});

test("site.js does nothing on a page without the meta tag", async () => {
  await onPage("<body></body>", { fetch: async () => assert.fail("no request") }, async (document) => {
    await import(`${SITE}site.js?bare`);
    assert.equal(document.querySelector(".place"), null);
  });
});

test("waiting.js asks on its own, waits a beat, and goes to the map with the hash", async () => {
  const replies = [{ state: "working", step: "found" }, { state: "ready", address: "/encode/uvicorn" }];
  const sent = [];
  const fetchStub = async (url, init) => {
    sent.push(`${init.method} ${url}`);
    return { status: 200, json: async () => replies.shift() };
  };
  const gone = [];
  const page = '<div id="waiting" data-repo="encode/uvicorn" data-package=""><p id="waiting-message"></p><ol id="steps"><li></li><li></li><li></li></ol></div>';
  const timers = { setTimeout: (fn) => setImmediate(fn) };
  const location = { hash: "#/uvicorn.protocols", assign: (url) => gone.push(url) };
  await onPage(page, { fetch: fetchStub, location, ...timers }, async () => {
    await import(`${SITE}waiting.js?entry`);
    await until(() => gone.length);
    assert.deepEqual(gone, ["/encode/uvicorn#/uvicorn.protocols"]);
    assert.deepEqual(sent, ["POST /-/maps/encode/uvicorn", "GET /-/maps/encode/uvicorn"]);
  });
});
