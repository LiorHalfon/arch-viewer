// The saved map's page: the viewer is loaded by the page itself, this adds the header.
import { openPanel } from "/-/ui/panel.js";

import { start } from "./bar.js";

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const meta = document.querySelector('meta[name="archview-hosted"]');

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
