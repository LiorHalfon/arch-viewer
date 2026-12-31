# 24. The demo video is made in code

Date: 2026-12-13

The pizzeria this names became `examples/shop` (ADR 0030).

## Status

Accepted. Replaces the recorded GIF and `scripts/record_demo.py`. Revised on 2026-12-14,
after the first cut was reviewed: part of the video shows the real viewer again, and it
has music. Revised on 2026-12-19: the README's GIF moved from `docs/images/` to the
`media` branch.

## Context

The README's GIF was a screen recording of the viewer: Playwright drove the real page
on the pizzeria, and ffmpeg turned the recording into a 1080 px GIF. It was accurate,
but too small to read once shared. In a LinkedIn or Reddit feed a 16:9 clip is shown at
a phone's width, so the viewer's 14 px labels and the panel's code ended up a few
pixels tall, and a recording can only show the page at the size it was recorded.

## Decision

- The video is a [Remotion](https://www.remotion.dev/) project in `video/`, with its own
  `package.json`, apart from the Python package and its CI.
- Everything it shows comes from archview itself. `npm run assets` analyses
  `examples/pizzeria`, draws each view with the viewer's own `layout.js` and `draw.js`
  in export mode, takes the real `archview check` output, and writes them to
  `video/src/generated/archview.ts`. The `Video` workflow regenerates that file and fails
  if it differs from the committed one, so the video cannot drift from the tool.
- The longest scene is the real viewer, not a drawing of it. `npm run assets` also builds
  the pizzeria's static demo (ADR 0022), and `scripts/capture.mjs` drives it in a
  headless browser through what the scene shows: into two packages, back up, Find, a
  file's source, a box's hover card, the graph coloured by zone and the metrics table. It keeps a
  screenshot of each step at three times the pixels, and where each box, file and button
  sat. The scene plays them back inside a browser window, with a mouse that moves and
  clicks on those places and a camera that leans in on the code, the card and the table,
  so they stay readable. Tall formats crop to what the mouse is on.
- The capture uses Inter and JetBrains Mono instead of the system fonts the viewer asks
  for, so macOS and Linux render the same frames. The screenshots stay out of git: they
  differ by a pixel between systems, and CI makes them fresh before it renders.
- The check's output is explained part by part: the import, the reasons beside the rules
  file they come from, what the import can cause, and the hint. (Until 2026-12-31 a scene
  after it selected a line and showed the sentence from ADR 0023.)
- One scene opens a public repo's map on archkeep.dev. Its two pictures are in git, since
  they show a live site and somebody else's code, and `npm run capture-repo` retakes them.
- The rules file is shown as it is in the repo, `pizzeria/kitchen/stations/archview.toml`
  without its comments, taken by `npm run assets` like the check's output. The rule the
  check then reports as broken is lit.
- Captions say what the reader gets, in a few words, not how the drawing works. The
  check's says that it is deterministic and that agents run it before they finish.
- The music is a 48-second track made for the video (a 34-second one until 2026-12-31, when
  some of its bars were repeated to make time to explain the check's message). The video runs exactly as long, and
  each cut falls on one of its bars.
- It renders in three frames: 1920x1080, 1080x1350 for feeds and 1080x1920 for
  stories. Captions are at least 38 px and the terminal's code at least 30 px in each.
  Every scene puts its caption where the viewer scene does, clear of what stories cover.
- The README keeps a GIF, 1280 px wide and made from the wide render, because GitHub
  does not play a video file from the repository inline.
- Since 2026-12-19 that GIF is on the `media` branch, which shares no history with `main`
  and always holds one commit with one file. The README links to
  `https://raw.githubusercontent.com/LiorHalfon/arch-viewer/media/demo.gif`. Each new GIF
  used to be committed to `main`: seven versions had added about 31 MB to the history
  that every clone downloads. That history is not rewritten, so the 31 MB stays, but it
  no longer grows.
- Rendering and publishing are two commands. `npm run render` writes `video/out/demo.gif`,
  which git ignores, and somebody looks at it. `npm run publish-gif` then replaces the
  commit on `media` with a force push. With `-- --dry-run` it pushes nothing and says what
  it would have pushed.
- `docs/images/demo.gif` stays on `main`, frozen. The README pages of releases up to 0.9.0
  are on PyPI, cannot be changed, and link to it there.
- The `Video` workflow renders every format on pull requests that touch the video, the
  pizzeria or the viewer's drawing, and keeps them as an artifact for review.

## Consequences

- Changing the video is a code change with a diff, and it re-renders identically.
- Rendering now also needs Playwright's headless Chromium, for the capture, besides
  Remotion's own Chrome.
- A change to the viewer's page can break the capture or move what the mouse points at.
  The capture fails if a step's element is missing, and the scene fails if a place it
  names is gone, so neither breaks quietly; the frames still need a look.
- Remotion's licence is free for individuals and companies of up to three people, not
  an open source licence. It is only used to render the video, never in archview's
  runtime path, so N5 (permissive dependencies only) still holds for the tool.
- A Node project and a headless Chrome are needed to render, and only to render.
- A new GIF is public as soon as it is published, not when a pull request merges. Publish
  it once the change it shows is on `main`.
- The `media` branch keeps no older versions. An old GIF comes back by rendering the
  commit it was made from.
- Deleting the `media` branch breaks the image in the README, and on PyPI for every
  release after 0.9.0.
