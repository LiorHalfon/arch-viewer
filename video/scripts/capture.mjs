// Drive the real viewer through what the video shows and keep a screenshot of each step,
// with where every box, file row and button sits, so the video can put the mouse on them.
//
//   node scripts/capture.mjs <site-folder>     # run by `npm run assets`
//
// <site-folder> is the pizzeria's static demo, built by scripts/assets.py. Writes
// public/ui/*.png and src/generated/ui.ts; both stay out of git, since a browser on
// another system draws the text a pixel or two differently.
import { createReadStream, mkdirSync, rmSync, statSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
import { extname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const site = resolve(process.argv[2] ?? "");
const video = fileURLToPath(new URL("..", import.meta.url));
const out = join(video, "public", "ui");
const VIEWPORT = { width: 1360, height: 640 };
const SCALE = 3; // device pixels per CSS pixel, so the video can zoom in and stay sharp

// The viewer's own fonts are the system's, which differ between macOS and Linux; the
// video uses Inter and JetBrains Mono, so the frames look the same wherever they render.
const FONTS = "https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&family=JetBrains+Mono:wght@400;700&display=block";
const FONT_CSS = `body, .graph .node text { font-family: Inter, sans-serif; }
:root { --mono: "JetBrains Mono", monospace; }`;

const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".svg": "image/svg+xml" };
const server = createServer((req, res) => {
  const path = join(site, decodeURIComponent(new URL(req.url, "http://x").pathname));
  const file = path.endsWith("/") ? join(path, "index.html") : path;
  try {
    if (!statSync(file).isFile()) throw new Error();
  } catch {
    res.writeHead(404).end();
    return;
  }
  res.writeHead(200, { "content-type": TYPES[extname(file)] ?? "application/octet-stream" });
  createReadStream(file).pipe(res);
}).listen(0);
const url = `http://127.0.0.1:${server.address().port}/`;

// Where each thing a step may point at sits, in CSS pixels of the viewport.
const PLACES = `(() => {
  const at = (el) => { const r = el.getBoundingClientRect(); return { x: r.x, y: r.y, w: r.width, h: r.height }; };
  const seen = (el) => el && el.getClientRects().length && !el.closest("[hidden]");
  const out = {};
  for (const g of document.querySelectorAll("#graph g.node")) out["box:" + g.dataset.id] = at(g.querySelector("rect.shape:not(.tab)") || g);
  for (const g of document.querySelectorAll("#graph g.edge")) out["line:" + g.dataset.source + ">" + g.dataset.target] = at(g);
  for (const row of document.querySelectorAll("#tree-body .row[data-id]")) if (seen(row)) out["file:" + row.dataset.id] = at(row);
  for (const a of document.querySelectorAll("#crumbs a")) out["crumb:" + a.textContent] = at(a);
  for (const r of document.querySelectorAll('#view-menu input[name="colour"]')) if (seen(r)) out["colour:" + r.value] = at(r.closest("label"));
  for (const tr of document.querySelectorAll("#panel tbody tr[data-id]")) out["row:" + tr.dataset.id] = at(tr);
  document.querySelectorAll("#finder li[data-i]").forEach((li, i) => { if (seen(li)) out["found:" + i] = at(li); });
  const named = { tree: "#tree", stage: "#stage", panel: "#panel", card: ".hovercard", files: "#tree-toggle", view: "#view-menu summary",
    metrics: "#metrics-table", rules: "#rules", up: "#up", find: "#find", finder: "#finder input", source: "#panel .source", table: "#panel table.metrics",
    explain: "#panel-title [data-explain]" };
  for (const [key, sel] of Object.entries(named)) { const el = document.querySelector(sel); if (seen(el)) out[key] = at(el); }
  return out;
})()`;

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: VIEWPORT, deviceScaleFactor: SCALE, colorScheme: "light", reducedMotion: "reduce" });
const problems = [];
page.on("pageerror", (e) => problems.push(e.message));
page.on("console", (m) => m.type() === "error" && problems.push(m.text()));

const settle = async () => {
  await page.waitForLoadState("networkidle");
  await page.evaluate("document.fonts.ready");
  await page.waitForTimeout(250);
};
// Code that runs in the page is passed as text: it sees the page's globals, not Node's.
const showing = (root) => page.waitForFunction(`document.querySelector("#graph g.node") && location.hash.startsWith("#/${root}")`);
const box = (id) => page.locator(`#graph g.node[data-id="${id}"]`);

rmSync(out, { recursive: true, force: true });
mkdirSync(out, { recursive: true });
const shots = [];
// The side panel as wide as a reader would drag it, so lines of code fit.
const PANEL = 540;
async function shoot(name, settled = true) {
  await page.evaluate(`document.getElementById("main").style.setProperty("--panel-w", "${PANEL}px")`);
  if (settled) await settle();
  await page.screenshot({ path: join(out, `${name}.png`) });
  shots.push({ name, hash: await page.evaluate("location.hash"), places: await page.evaluate(PLACES) });
  console.log(`ui/${name}.png`);
}

// The steps, in the order the video shows them. The legend is turned off: at this size
// it covers boxes, and the video names what it needs to.
await page.goto(`${url}#/pizzeria`);
await page.addStyleTag({ url: FONTS });
await page.addStyleTag({ content: FONT_CSS });
await page.waitForSelector("#graph g.node");
await page.evaluate('document.getElementById("opt-legend").click()');
const away = () => page.mouse.move(VIEWPORT.width - 2, VIEWPORT.height - 2);
await shoot("top");

await box("pizzeria.kitchen").click();
await showing("pizzeria.kitchen");
await away();
await shoot("kitchen");

await box("pizzeria.kitchen.stations").click();
await showing("pizzeria.kitchen.stations");
await away();
await shoot("stations");

// Back up with the toolbar's arrow, which sits over the graph: in the tall formats the
// camera can then keep the arrow, Find and the graph in one frame.
await page.click("#up");
await page.waitForFunction('location.hash === "#/pizzeria.kitchen"');
await box("pizzeria.kitchen.stations").waitFor();
await away();
await shoot("up");

// Find, one shot per key, so the video can show the name being typed.
const WORD = "boxing";
await page.keyboard.press("/");
await page.waitForSelector("#finder:not([hidden])");
await shoot("find0");
for (let i = 1; i <= WORD.length; i++) {
  await page.keyboard.type(WORD[i - 1]);
  await page.waitForTimeout(120);
  await shoot(`find${i}`, false);
}
await page.waitForSelector("#finder li[data-i]");

await page.keyboard.press("Enter");
await showing("pizzeria.kitchen.stations");
await page.waitForSelector("#graph g.node.flash");
await shoot("found");

// The panel takes room from the graph, which the viewer does not refit; a reader would
// press Fit, so the capture does.
const fit = () => page.evaluate('document.getElementById("zoom-fit").click()');
await page.click('#tree-body .row[data-id="pizzeria.kitchen.stations.boxing"]');
await page.waitForSelector("#panel .source");
await fit();
await shoot("source");

await box("pizzeria.kitchen.stations.oven").hover();
await page.waitForSelector(".hovercard:not([hidden])");
await shoot("card");

await away();
await page.click("#view-menu summary");
await shoot("menu");

await page.click('#view-menu input[name="colour"][value="zone"]');
await shoot("zone");

if (!(await page.isVisible("#metrics-table"))) throw new Error("the View menu closed after picking a colouring; the video expects it open");
await page.click("#metrics-table");
await page.waitForSelector("#panel table.metrics");
await shoot("metrics");

await browser.close();
server.close();
if (problems.length) throw new Error(`the viewer reported errors:\n${problems.join("\n")}`);

const generated = join(video, "src", "generated");
mkdirSync(generated, { recursive: true });
writeFileSync(join(generated, "ui.ts"),
  "// Written by scripts/capture.mjs (npm run assets). Not in git. Do not edit.\n"
  + "export type Place = { x: number; y: number; w: number; h: number };\n"
  + `export const VIEWPORT = ${JSON.stringify(VIEWPORT)};\n`
  + `export const SCALE = ${SCALE};\n`
  + `export const shots: { name: string; hash: string; places: Record<string, Place> }[] = ${JSON.stringify(shots, null, 1)};\n`);
