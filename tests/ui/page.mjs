// The real viewer in a page for the Node tests: index.html in jsdom, app.js and everything
// it imports, the vendored Graphviz, and a server that gives the shop's own answers
// (tests/golden/shop-answers.json, which pytest keeps equal to what the server says).
//
// The modules share one state, so a test file opens one viewer and its tests use it one
// after the other. jsdom lays nothing out: every element is 0 px wide unless given a size
// here, and what it has no version of (pointer capture, a canvas) is a small stand-in.
import fs from "node:fs";
import { createRequire } from "node:module";

import { JSDOM } from "jsdom";

import { snapshotKey } from "../../src/archkeep/ui/snapshot.js";

const require = createRequire(import.meta.url);
const UI = new URL("../../src/archkeep/ui/", import.meta.url);
const GOLDEN = new URL("../golden/shop-answers.json", import.meta.url);

export const shopAnswers = () => JSON.parse(fs.readFileSync(GOLDEN, "utf8"));
export const CHECKOUT = "shop.orders.checkout";

const tick = () => new Promise((resolve) => setImmediate(resolve));

// Waits for what a click started: a request, a hash change, a redraw.
export async function until(what, said = what.toString()) {
  const give = performance.now() + 5000;
  while (!what()) {
    if (performance.now() > give) throw new Error(`still waiting for ${said}`);
    await tick();
  }
}

// What the server says to one request, from `answers`. An answer may be a function, for one
// that changes; a missing one is the server's 404.
function server(answers, requests) {
  return async (path, options = {}) => {
    requests.push({ path, method: options.method ?? "GET" });
    const key = path.startsWith("/api/") ? snapshotKey(path) : path;
    const answer = typeof answers[key] === "function" ? answers[key]() : answers[key];
    if (answer === undefined) {
      return { ok: false, statusText: "Not Found", json: async () => ({ detail: `no answer for ${key}` }) };
    }
    if (answer instanceof Error) return { ok: false, statusText: answer.message, json: async () => { throw new Error("not JSON"); } };
    const type = typeof answer === "string" ? "text/plain" : "application/json";
    return { ok: true, headers: new Headers({ "content-type": type }), json: async () => structuredClone(answer), text: async () => answer };
  };
}

function standIns(window, { narrow }) {
  const media = new Map();
  const matchMedia = (query) => {
    if (!media.has(query)) {
      const list = new window.EventTarget();
      list.matches = query.includes("max-width") && narrow;
      media.set(query, list);
    }
    return media.get(query);
  };
  const { Element, SVGElement } = window;
  Element.prototype.setPointerCapture = () => {};
  Element.prototype.scrollIntoView = function scrollIntoView() { this.dataset.scrolledTo = "yes"; };
  // The screen and the drawing share one coordinate system here: zoom 1, no scroll.
  SVGElement.prototype.createSVGPoint = () => ({ matrixTransform() { return { x: this.x, y: this.y }; } });
  SVGElement.prototype.getScreenCTM = () => ({ inverse: () => null });
  const observers = [];
  class ResizeObserver {
    constructor(changed) { observers.push(changed); }
    observe() {}
  }
  const CSS = { escape: (text) => String(text).replace(/[^\w-]/g, (c) => `\\${c}`) };
  return { matchMedia, media, ResizeObserver, observers, CSS };
}

// Starts the viewer and waits for its first view. `answers` are the server's, `hash` the
// link it was opened with, `narrow` a phone's width, `options` what localStorage held,
// `snapshot` the note of a static site, which then answers instead of the server.
export async function openViewer({ answers = shopAnswers(), hash = "", narrow = false, options = null, optionsKey = "archkeep.options", snapshot = null, hljs = null } = {}) {
  const html = fs.readFileSync(new URL("index.html", UI), "utf8").replace(/<script .*<\/script>/g, "");
  const meta = snapshot === null ? "" : '<meta name="archkeep-snapshot" content="snapshot.json">';
  const { window } = new JSDOM(html.replace("</head>", `${meta}</head>`), { url: `http://localhost/${hash}`, pretendToBeVisual: true });
  if (options) window.localStorage.setItem(optionsKey, typeof options === "string" ? options : JSON.stringify(options));
  const requests = [];
  const fake = standIns(window, { narrow });
  const served = snapshot === null ? answers : { "snapshot.json": snapshot };
  const globals = {
    window, document: window.document, location: window.location, navigator: window.navigator, localStorage: window.localStorage,
    addEventListener: window.addEventListener.bind(window), getComputedStyle: window.getComputedStyle.bind(window),
    matchMedia: fake.matchMedia, ResizeObserver: fake.ResizeObserver, CSS: fake.CSS,
    Viz: require("../../src/archkeep/ui/vendor/viz-global.js"), fetch: server(served, requests),
  };
  if (hljs) { globals.hljs = hljs; window.hljs = hljs; }
  for (const [name, value] of Object.entries(globals)) Object.defineProperty(globalThis, name, { value, configurable: true, writable: true });
  console.debug = () => {};  // the routing times

  const { document } = window;
  const $ = (id) => document.getElementById(id);
  const find = (selector) => document.querySelector(selector);
  const all = (selector) => [...document.querySelectorAll(selector)];
  const size = (id, w, h) => Object.defineProperties($(id), { clientWidth: { value: w, configurable: true }, clientHeight: { value: h, configurable: true } });
  size("stage", 1000, 700);
  size("main", 1400, 700);
  const { state } = await import("../../src/archkeep/ui/state.js");
  await import("../../src/archkeep/ui/app.js");
  await until(() => state.view || /Could not start|no answer/.test($("graph").textContent), "the first view");
  await tick();

  const fire = (target, type, init = {}) => {
    const Kind = /^pointer/.test(type) ? window.PointerEvent : /^key/.test(type) ? window.KeyboardEvent : type === "wheel" ? window.WheelEvent
      : /^(mouse|click|dbl|context)/.test(type) ? window.MouseEvent : window.Event;
    const event = new Kind(type, { bubbles: !/enter|leave/.test(type), cancelable: true, ...init });
    const on = typeof target === "string" ? find(target) : target;
    if (!on) throw new Error(`nothing matches ${target}`);
    on.dispatchEvent(event);
    return event;
  };
  return {
    window, document, $, find, all, fire, size, state, requests, answers, media: fake.media, observers: fake.observers,
    click: (target, init) => fire(target, "click", init),
    key: (key, init = {}, target = document.body) => fire(target, "keydown", { key, ...init }),
    box: (id) => find(`#graph g.node[data-id="${id}"]`),
    line: (source, target) => find(`#graph g.edge[data-source="${source}"][data-target="${target}"]`),
    text: (target) => (typeof target === "string" ? find(target) : target)?.textContent.replace(/\s+/g, " ").trim(),
    lit: () => all("#graph g.node.related").map((g) => g.dataset.id.split(".").pop()).sort(),
    toast: () => ($("toast").hidden ? null : $("toast").textContent),
    // A fresh look at a place: nothing in the panel, nothing in focus, no toast.
    async start(link = "#/shop") {
      $("toast").hidden = true;
      $("keys-help").hidden = true;
      for (let i = 0; i < 2; i += 1) fire(document.body, "keydown", { key: "Escape" });
      await this.visit(link);
      requests.length = 0;
    },
    // Goes to a place by its link, and waits for it.
    async visit(link) {
      state.view = null;
      if (window.location.hash === link) window.dispatchEvent(new window.Event("hashchange"));
      else window.location.hash = link;
      await until(() => state.view, link);
      await tick();
    },
  };
}
