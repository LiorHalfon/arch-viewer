// The words and small decisions of the pages, with no page and no network in them.

const UNITS = [["day", 86400], ["hour", 3600], ["minute", 60]];
const STEPS = ["found", "downloaded", "drawing"];
const HOUR = 3600;
const DRAWING = 2;

// How long ago, in the biggest whole unit: "just now", "1 minute ago", "2 days ago".
export function ago(seconds) {
  const unit = UNITS.find(([, size]) => seconds >= size);
  if (!unit) return "just now";
  const count = Math.floor(seconds / unit[1]);
  return `${count} ${unit[0]}${count === 1 ? "" : "s"} ago`;
}

function drawing(files) {
  if (typeof files !== "number") return "Drawing";
  return `Drawing ${files} ${files === 1 ? "file" : "files"}`;
}

// The three lines of the waiting page. A step is done when the server reports it; drawing is done when the page opens.
export function stepsText(status) {
  const at = STEPS.indexOf(status && status.step);
  const texts = ["Found the repo", "Downloaded", drawing(status && status.files)];
  return texts.map((text, i) => ({ text, done: i <= at && i < DRAWING }));
}

// A map more than an hour past its last check should be checked again.
export const needsCheck = (checked, now) => now - checked > HOUR;

// What the page says when the server refuses its request (a 403): asking again cannot help.
export const REFUSED = {
  state: "none",
  html: `<h1>This page could not ask for the map</h1><p>The server did not accept this page's request. <a href="/">Go to the home page</a> and open the repo from there.</p>`,
};

const TODO = { ready: "open", none: "show" };

// What the page does with a status: no status at all (a 404) means ask again.
export const next = (status) => (status ? TODO[status.state] ?? "wait" : "ask");

// The address of a repo's map job (`file` false) or saved map (`file` true).
export function mapPath(repo, pkg, file = false) {
  const query = pkg ? `?package=${encodeURIComponent(pkg)}` : "";
  return `/-/${file ? "map" : "maps"}/${repo}${query}`;
}
