// Publish video/out/demo.gif as the README's GIF: the only commit on the `media` branch
// (ADR 0024), so main's history never holds another copy.
//
//   npm run publish-gif                 # force-pushes the GIF to origin's media branch
//   npm run publish-gif -- --dry-run    # the same steps, but the push sends nothing
//
// Render first (npm run render) and look at the GIF: the README shows it within minutes.
import { execFileSync } from "node:child_process";
import { statSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";

const video = fileURLToPath(new URL("..", import.meta.url));
const GIF = "out/demo.gif";
const BRANCH = "refs/heads/media";

// Strict, so a misspelt --dry-run stops here instead of publishing. Without the `--`, npm
// keeps the flag for itself and only says so in the environment.
const { values } = parseArgs({ options: { "dry-run": { type: "boolean", default: false } } });
const dryRun = values["dry-run"] || process.env.npm_config_dry_run === "true";

const git = (args, input) => execFileSync("git", args, { cwd: video, input, encoding: "utf8" }).trim();

const gif = statSync(video + GIF, { throwIfNoEntry: false });
if (!gif) {
  console.error(`video/${GIF} is not there: run npm run render, look at the GIF, then publish it`);
  process.exit(1);
}
console.log(`video/${GIF}: ${(gif.size / 1e6).toFixed(1)} MB, rendered ${gif.mtime.toLocaleString()}`);

// Built from git's objects, so neither the working tree nor the index changes.
const blob = git(["hash-object", "-w", GIF]);
const tree = git(["mktree"], `100644 blob ${blob}\tdemo.gif\n`);
const commit = git(["commit-tree", tree, "-m", "The README's demo GIF",
  "-m", "Always a single commit, replaced when the GIF changes (ADR 0024 on main)."]);

execFileSync("git", ["push", "--force", ...(dryRun ? ["--dry-run"] : []), "origin", `${commit}:${BRANCH}`],
  { cwd: video, stdio: "inherit" });
console.log(dryRun
  ? `dry run: nothing was pushed; ${commit} would be the only commit on media`
  : "published to media; GitHub may serve the old GIF for about five minutes");
