// Render the demo in every format, stills to check, and the README's GIF.
//
//   npm run render                # writes video/out/
//   npm run render -- --stills    # only the stills, two per scene per format, as PNG
//   npm run render -- --readme    # also replaces docs/images/demo.gif
//
// Needs ffmpeg on the PATH for the GIF, and Node 22.18 or later (it reads
// src/timeline.ts directly). Remotion downloads its own headless Chrome the first time.
import { execFileSync } from "node:child_process";
import { copyFileSync, mkdirSync, statSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { CHECKPOINTS } from "../src/timeline.ts";

const video = fileURLToPath(new URL("..", import.meta.url));
const out = `${video}out/`;
const FORMATS = { Wide: "archview-1920x1080.mp4", Feed: "archview-1080x1350.mp4", Story: "archview-1080x1920.mp4" };
const GIF = { width: 1280, fps: 12 };

const run = (cmd, args) => execFileSync(cmd, args, { cwd: video, stdio: "inherit" });

mkdirSync(out, { recursive: true });
for (const id of Object.keys(FORMATS)) {
  run("npx", ["remotion", "render", "src/index.ts", id, `out/stills/${id}`, `--frames=${CHECKPOINTS.join(",")}`,
    "--image-format=png", `--image-sequence-pattern=${id}-[frame].[ext]`]);
}
if (process.argv.includes("--stills")) process.exit(0);

for (const [id, file] of Object.entries(FORMATS)) {
  run("npx", ["remotion", "render", "src/index.ts", id, `out/${file}`, "--codec=h264", "--crf=18"]);
}
// One palette for the whole clip keeps the GIF's flat colours exact.
run("ffmpeg", [
  "-y", "-loglevel", "error", "-i", `out/${FORMATS.Wide}`, "-vf",
  `fps=${GIF.fps},scale=${GIF.width}:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=96:stats_mode=full[p];[b][p]paletteuse=dither=none`,
  "out/demo.gif",
]);
for (const file of [...Object.values(FORMATS), "demo.gif"]) {
  console.log(`${file}: ${(statSync(out + file).size / 1e6).toFixed(1)} MB`);
}
if (process.argv.includes("--readme")) {
  copyFileSync(`${out}demo.gif`, `${video}../docs/images/demo.gif`);
  console.log("replaced docs/images/demo.gif");
}
