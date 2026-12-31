import { mkdirSync } from "node:fs";
import { chromium } from "playwright";

// Two pictures of a public repo's map on the live archkeep.dev, for src/scenes/Repo.tsx:
//
//   npm run capture-repo        # writes public/repo/wide.png and tall.png
//
// These are in git and `npm run assets` leaves them alone: they show a live site and
// somebody else's repo, so taking them again gives another picture. Run it by hand when
// the hosted viewer looks different.
const REPO = "fastapi/fastapi"; // the one Repo.tsx names
const SIZES = { wide: { width: 1640, height: 704 }, tall: { width: 1000, height: 852 } }; // the map's place in Repo.tsx

mkdirSync("public/repo", { recursive: true });
const browser = await chromium.launch();
for (const [name, size] of Object.entries(SIZES)) {
  const page = await browser.newPage({ viewport: { width: size.width, height: size.height + 200 }, deviceScaleFactor: 2, colorScheme: "light", reducedMotion: "reduce" });
  await page.goto(`https://archkeep.dev/${REPO}`, { waitUntil: "networkidle" });
  await page.waitForSelector("#graph g.node");
  // The map alone: no file list, and the window as tall as makes the map's part fit exactly.
  const stage = () => page.locator("#stage").boundingBox();
  if ((await stage()).width < size.width) await page.click("#tree-toggle");
  const { height } = await stage();
  await page.setViewportSize({ width: size.width, height: Math.round(size.height + 200 + size.height - height) });
  await page.evaluate("document.querySelector('#legend').hidden = true"); // the video has no time to read it
  await page.waitForTimeout(300);
  await page.click("#zoom-fit");
  await page.mouse.move(0, 0);
  await page.waitForTimeout(500);
  const at = await stage();
  await page.screenshot({ path: `public/repo/${name}.png`, clip: { ...at, height: size.height } });
}
await browser.close();
