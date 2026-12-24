// The waiting page: ask for the map, poll once a second, then open it.
import { mapPath, next, REFUSED, stepsText } from "./text.js";

const SECOND = 1000;
const TROUBLE = Symbol("trouble");

// One request. A 404 is `null` (no job, ask again); a 403 is REFUSED; a network error or a 5xx is TROUBLE.
async function send(root, env, method) {
  const { repo, package: pkg } = root.dataset;
  try {
    const reply = await env.fetch(mapPath(repo, pkg), { method });
    if (reply.status === 404) return null;
    if (reply.status === 403) return REFUSED;
    return reply.status >= 500 ? TROUBLE : await reply.json();
  } catch {
    return TROUBLE;
  }
}

function showSteps(root, status) {
  const items = root.querySelectorAll("#steps li");
  stepsText(status).forEach(({ text, done }, i) => {
    items[i].textContent = text;
    items[i].classList.toggle("done", done);
  });
}

// The page either waits, with its heading and steps, or shows an answer in their place.
function setAnswered(root, answered) {
  const { repo } = root.dataset;
  root.querySelectorAll(":scope > h1, #steps").forEach((node) => { node.hidden = answered; });
  root.ownerDocument.title = answered ? `${repo}: no map` : `Reading ${repo}`;
}

// The server's own words, which may hold a Retry button.
function showMessage(root, env, html) {
  setAnswered(root, true);
  const message = root.querySelector("#waiting-message");
  message.innerHTML = html;
  const retry = message.querySelector(".retry");
  if (!retry) return;
  retry.addEventListener("click", () => {
    message.textContent = "";
    setAnswered(root, false);
    run(root, env);
  });
}

export async function run(root, env) {
  let method = "POST";
  for (;;) {
    const status = await send(root, env, method);
    const todo = status === TROUBLE ? "wait" : next(status);
    if (todo === "open") return env.go(status.address + env.hash());
    if (todo === "show") return showMessage(root, env, status.html);
    method = todo === "ask" ? "POST" : "GET";
    if (todo === "wait" && status !== TROUBLE) showSteps(root, status);
    await env.sleep(SECOND);
  }
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

export function pageEnv() {
  return {
    fetch: (url, init) => fetch(url, init),
    sleep,
    go: (url) => location.assign(url),
    hash: () => location.hash,
  };
}

const root = typeof document === "undefined" ? null : document.getElementById("waiting");
if (root) run(root, pageEnv());
