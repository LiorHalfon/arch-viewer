# The demo video

The video in the README and in posts about archkeep, made in code with
[Remotion](https://www.remotion.dev/), so it can be changed and rendered again when the
viewer changes, instead of being recorded by hand.

It walks through `examples/shop` in the real viewer: into the business rules and their
checkout, back up and Find, a glance at a file's source, then most of its time on the
metrics (a box's card, the graph coloured by zone, the metrics table). Then the rules
file the check reads, with the rule that breaks lit, the real `archkeep check` output
explained part by part (the import, the reasons and where the rules file gives them, what
the import can cause, the hint), and the map archkeep.dev draws of a public repo (`npm run capture-repo` takes its
picture from the live site; it stays in git). Everything it shows comes from archkeep itself:

- `npm run assets` analyses the shop and draws each view with the viewer's own
  `draw.js` into `src/generated/archkeep.ts`, with the check's output and the checkout's
  `archkeep.toml`. CI fails if that file is out of date.
- It also builds the shop's static demo and has `scripts/capture.mjs` drive the
  viewer in a headless browser, step by step, saving a screenshot of each step and where
  every box, file and button sat into `public/ui/` and `src/generated/ui.ts`. The scene
  in `src/scenes/App.tsx` plays those back with the mouse, the clicks and a camera that
  leans in on what there is to read. These files stay out of git, since another system
  draws the text a pixel differently; `npm run assets` makes them again.

The music is `public/music/glossy-funk-pocket.m4a`, made for this video with Suno,
with a few of its bars repeated to give the check's message the time it needs. The
video runs as long as it does, and its cuts fall on the song's bars (`src/timeline.ts`).

```bash
cd video
npm ci
npx playwright install chromium-headless-shell   # once, for the capture
npm run assets                 # draw and capture; again after the shop or the viewer changes
npm run studio                 # preview and scrub in the browser
npm run render                 # every format into video/out/
npm run render -- --stills     # only PNG stills, two per scene per format, to check
npm run publish-gif            # put out/demo.gif in the README
npm run publish-gif -- --dry-run   # only say what that would push
```

The README shows the GIF from the `media` branch, which holds that one file in one commit.
`npm run publish-gif` replaces the commit with a force push, and the README shows the new
GIF within minutes, so look at `out/demo.gif` first. `docs/images/demo.gif` is an older copy that
stays as it is, because the README pages already on PyPI link to it (ADR 0024).

| Format | Size | For |
| --- | --- | --- |
| Wide | 1920x1080 | the README (as a 1280 px GIF), YouTube, Show HN |
| Feed | 1080x1350 | LinkedIn and Reddit feeds |
| Story | 1080x1920 | stories and shorts |

Captions are at least 38 px tall and the terminal's code at least 30 px in every format,
so they stay readable when a feed shows the video at a phone's width. Every scene puts its
caption in the same place, so nothing jumps at a cut, and in the story format that place
stays clear of the top and bottom that the apps cover with their own buttons. Rendering needs ffmpeg for the
GIF; Remotion fetches its own headless Chrome. The CI workflow `Video` renders all three, and the stills, on every
pull request that touches the video or the viewer, and keeps them as a downloadable
artifact. Remotion's agent skills (`npx remotion skills add`) help when
editing the scenes with a coding agent.

Remotion is free for individuals and companies of up to three people; see its
[licence](https://www.remotion.dev/license).
