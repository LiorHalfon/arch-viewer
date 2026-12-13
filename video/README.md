# The demo video

The video in the README and in posts about archview, made in code with
[Remotion](https://www.remotion.dev/), so it can be changed and rendered again when the
viewer changes, instead of being recorded by hand.

It walks through `examples/pizzeria`: the top-level packages, into the kitchen, the cycle
and the broken rule in its stations, the real `archview check` output, and a selected
line handing Claude its sentence. Everything it shows comes from archview itself:
`npm run assets` analyses the pizzeria and draws each view with the viewer's own
`draw.js` into `src/generated/archview.ts`. CI fails if that file is out of date.

```bash
cd video
npm ci
npm run studio                 # preview and scrub in the browser
npm run assets                 # after a change to the pizzeria or the viewer's drawing
npm run render                 # every format into video/out/
npm run render -- --stills     # only PNG stills, two per scene per format, to check
npm run render -- --readme     # also replaces docs/images/demo.gif
```

| Format | Size | For |
| --- | --- | --- |
| Wide | 1920x1080 | the README (as a 1280 px GIF), YouTube, Show HN |
| Feed | 1080x1350 | LinkedIn and Reddit feeds |
| Story | 1080x1920 | stories and shorts |

Captions are at least 42 px tall and code at least 32 px in every format, so they stay
readable when a feed shows the video at a phone's width. Rendering needs ffmpeg for the
GIF; Remotion fetches its own headless Chrome. The CI workflow `Video` renders all three, and the stills, on every
pull request that touches the video or the viewer's drawing, and keeps them as a
downloadable artifact. Remotion's agent skills (`npx remotion skills add`) help when
editing the scenes with a coding agent.

Remotion is free for individuals and companies of up to three people; see its
[licence](https://www.remotion.dev/license).
