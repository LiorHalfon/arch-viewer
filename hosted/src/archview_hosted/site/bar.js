// The header of a saved map's page: where it came from, how old it is, the other packages,
// what to run on your own code, and a quiet check that the map is still the newest.
import { ago, mapPath, needsCheck } from "./text.js";

const SECOND = 1000;
const POLLS = 300;
const GITHUB = "https://github.com";
const DEMO = "https://liorhalfon.github.io/arch-viewer/";

function el(doc, tag, attrs = {}, ...children) {
  const node = doc.createElement(tag);
  for (const [name, value] of Object.entries(attrs)) node.setAttribute(name, value);
  node.append(...children);
  return node;
}

const link = (doc, href, text, attrs = {}) => el(doc, "a", { href, ...attrs }, text);

function placeText(doc, facts, now) {
  const { repo, commit, made } = facts;
  return el(doc, "span", { class: "hosted-place" },
    link(doc, `${GITHUB}/${repo}`, repo), " @ ",
    link(doc, `${GITHUB}/${repo}/tree/${commit}`, commit.slice(0, 7)),
    ` · ${ago(now - made)}`);
}

function packageLink(doc, facts, name) {
  const href = `/${facts.repo}?package=${encodeURIComponent(name).replaceAll("%2F", "/")}`;
  return link(doc, href, name, name === facts.package ? { "aria-current": "page" } : {});
}

function packageMenu(doc, facts) {
  const links = facts.packages.map((name) => packageLink(doc, facts, name));
  return el(doc, "details", { class: "menu", id: "package-menu" },
    el(doc, "summary", { title: "Other packages in this repo" }, facts.package),
    el(doc, "div", { class: "menu-body" }, ...links));
}

const RUN_BODY = `<p><code>uvx arch-viewer .</code></p>
<p>The same view for private code. Nothing leaves your machine.</p>
<p>On your own code, <code>archview check</code> also holds the code to rules you write: what each part may import. It fails when a change, yours or an agent's, breaks one.</p>
<p><a href="${DEMO}">See a demo with rules</a></p>`;

function runButton(doc, env) {
  const button = el(doc, "button", { type: "button", id: "run-yours" }, "Run it on your code");
  button.addEventListener("click", () => env.openPanel("Run it on your code", RUN_BODY));
  return button;
}

function notice(doc, env) {
  const button = el(doc, "button", { type: "button" }, "Show it");
  button.addEventListener("click", () => env.reload());
  const bar = el(doc, "div", { class: "site-bar", role: "status" }, "A newer map is ready.", button);
  doc.body.prepend(bar);
}

// The answer of one request, or null for a 404, a failure or no answer at all.
async function call(env, url, init) {
  try {
    const reply = await env.fetch(url, init);
    return reply.status === 200 ? await reply.json() : null;
  } catch {
    return null;
  }
}

async function settled(env, facts) {
  let status = await call(env, `${mapPath(facts.repo, facts.package)}&check=1`, { method: "POST" });
  for (let n = 0; n < POLLS && status && /^(waiting|working)$/.test(status.state); n++) {
    await env.sleep(SECOND);
    status = await call(env, mapPath(facts.repo, facts.package));
  }
  return status;
}

// A repo GitHub no longer has loses its map: only then does the page go.
async function dropped(env, facts) {
  const reply = await env.fetch(mapPath(facts.repo, facts.package, true)).catch(() => null);
  return reply !== null && reply.status === 404;
}

async function check(doc, env) {
  const { facts } = env;
  const status = await settled(env, facts);
  if (status && status.state === "ready" && status.commit !== facts.commit) notice(doc, env);
  if (status && status.state === "none" && (await dropped(env, facts))) env.reload();
}

export async function start(doc, env) {
  const { facts } = env;
  const place = doc.querySelector(".place");
  place.append(placeText(doc, facts, env.now()));
  if (facts.packages.length > 1) place.append(packageMenu(doc, facts));
  doc.querySelector(".tools").append(runButton(doc, env));
  if (needsCheck(facts.checked, env.now())) await check(doc, env);
}
