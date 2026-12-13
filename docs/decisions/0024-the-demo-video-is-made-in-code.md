# 24. The demo video is made in code

Date: 2026-12-13

## Status

Accepted. Replaces the recorded GIF and `scripts/record_demo.py`.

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
- The scenes animate the drawing through its own classes and data attributes
  (`g.node[data-id]`, `g.edge.cycle`, `g.edge.violation`), and a selected line shows
  the sentence from ADR 0023, so the video also demonstrates what an agent receives.
- It renders in three frames: 1920x1080, 1080x1350 for feeds and 1080x1920 for
  stories. Captions are at least 42 px and code at least 32 px in each.
- The README keeps a GIF, 1280 px wide and made from the wide render, because GitHub
  does not play a video file from the repository inline.
- The `Video` workflow renders every format on pull requests that touch the video, the
  pizzeria or the viewer's drawing, and keeps them as an artifact for review.

## Consequences

- Changing the video is a code change with a diff, and it re-renders identically.
- The video shows the drawing, not the whole page: the panel, the tree and the source
  view are no longer in the README's animation. The live demo (ADR 0022) shows them.
- Remotion's licence is free for individuals and companies of up to three people, not
  an open source licence. It is only used to render the video, never in archview's
  runtime path, so N5 (permissive dependencies only) still holds for the tool.
- A Node project and a headless Chrome are needed to render, and only to render.
