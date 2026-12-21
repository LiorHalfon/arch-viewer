// The saved map's page: the viewer is loaded by the page itself, this adds the header.
import { start } from "./bar.js";

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const meta = document.querySelector('meta[name="archview-hosted"]');

// The viewer's panel is fetched only when the Run button asks for it, so a failed fetch
// costs that one button and nothing else on the page.
async function openPanel(title, body) {
  try {
    const panel = await import("/-/ui/panel.js");
    panel.openPanel(title, body);
  } catch {
    // The panel could not load; the button does nothing.
  }
}

if (meta) {
  start(document, {
    facts: JSON.parse(meta.content),
    now: () => Date.now() / 1000,
    fetch: (url, init) => fetch(url, init),
    sleep,
    reload: () => location.reload(),
    openPanel,
  });
}
