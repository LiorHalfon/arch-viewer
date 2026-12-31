// Make the image a shared link to the public demo shows: scripts/pages/preview.png, the
// real viewer on the shop's checkout beside one sentence. Run it again when the viewer
// or the shop changes what the image shows, and look at it before committing:
//
//   uv run scripts/build_pages.py _site        # from the repo's root
//   node video/scripts/preview.mjs _site       # after npm ci in video/
//
// The text is the system's font, as in the viewer, so make it on macOS to keep its look.
import { readFileSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const site = resolve(process.argv[2] ?? "");
const out = fileURLToPath(new URL("../../scripts/pages/preview.png", import.meta.url));
const logo = readFileSync(new URL("../../docs/images/logo-light.svg", import.meta.url), "base64");
const CARD = { width: 1200, height: 630 };  // what og:image:width and height say
const SCALE = 1.4;  // the viewer drawn larger, since a feed shows the card at a third
// A narrow window, for its one-row header. It runs off the card's bottom edge, which
// leaves the notes under the diagram out and gives their room to the diagram.
const WINDOW = { width: 460, height: 482 };

const browser = await chromium.launch();
const look = { colorScheme: "light", reducedMotion: "reduce" };

const viewer = await browser.newPage({ viewport: WINDOW, deviceScaleFactor: SCALE, ...look });
viewer.on("pageerror", (e) => { throw e; });
await viewer.route("http://demo/**", (route) => {
  const path = new URL(route.request().url()).pathname;
  return route.fulfill({ path: join(site, path === "/" ? "index.html" : path) });
});
await viewer.goto("http://demo/#/shop.orders.checkout");
await viewer.waitForSelector("#graph g.node");
await viewer.evaluate('document.getElementById("zoom-fit").click()');
const shot = (await viewer.screenshot()).toString("base64");

const card = await browser.newPage({ viewport: CARD, ...look });
// The bottom left stays empty: X writes the page's title over it.
await card.setContent(`<!doctype html><style>
  body { margin: 0; height: 100vh; overflow: hidden; position: relative; background: #e3ecf6;
    color: #1d232b; font-family: -apple-system, system-ui, sans-serif; }
  .brand { position: absolute; left: 56px; top: 48px; height: 46px; }
  h1 { position: absolute; left: 56px; top: 128px; margin: 0; font-size: 60px; line-height: 1.14;
    font-weight: 700; letter-spacing: -.025em; }
  h1 span { color: #c62828; }
  .shot { position: absolute; right: 40px; top: 48px; width: ${WINDOW.width * SCALE}px;
    border-radius: 14px; box-shadow: 0 0 0 1px #c3cfdc, 0 16px 48px #1d232b38; }
</style>
<img class="brand" alt="" src="data:image/svg+xml;base64,${logo}">
<h1>See how<br>your code<br>fits together,<br><span>and what<br>breaks the rules</span></h1>
<img class="shot" src="data:image/png;base64,${shot}">`);
await card.waitForFunction("[...document.images].every((i) => i.complete)");
writeFileSync(out, await card.screenshot());
await browser.close();
console.log(out);
