# The demo video

The video in the README and in posts about archview, made in code with
[Remotion](https://www.remotion.dev/), so it can be changed and rendered again when the
viewer changes, instead of being recorded by hand.

It walks through `examples/pizzeria` in the real viewer: into the kitchen and its
stations, back up and Find, a glance at a file's source, then most of its time on the
metrics (a box's card, the graph coloured by zone, the metrics table). Then the rules
file the check reads, with the rule that breaks lit, the real `archview check` output,
and a selected line handing Claude its sentence. Everything it shows comes from archview itself:

- `npm run assets` analyses the pizzeria and draws each view with the viewer's own
  `draw.js` into `src/generated/archview.ts`, with the check's output and the stations'
  `archview.toml`. CI fails if that file is out of date.
- It also builds the pizzeria's static demo and has `scripts/capture.mjs` drive the
  viewer in a headless browser, step by step, saving a screenshot of each step and where
  every box, file and button sat into `public/ui/` and `src/generated/ui.ts`. The scene
  in `src/scenes/App.tsx` plays those back with the mouse, the clicks and a camera that
  leans in on what there is to read. These files stay out of git, since another system
  draws the text a pixel differently; `npm run assets` makes them again.

The music is `public/music/glossy-funk-pocket.m4a`, made for this video with Suno. The
video runs as long as it does, and its cuts fall on the song's bars (`src/timeline.ts`).

```bash
cd video
npm ci
npx playwright install chromium-headless-shell   # once, for the capture
npm run assets                 # draw and capture; again after the pizzeria or the viewer changes
npm run studio                 # preview and scrub in the browser
npm run render                 # every format into video/out/
npm run render -- --stills     # only PNG stills, two per scene per format, to check
npm run render -- --readme     # also replaces docs/images/demo.gif
```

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
