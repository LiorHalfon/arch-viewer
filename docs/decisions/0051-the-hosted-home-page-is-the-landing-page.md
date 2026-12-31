# 51. The hosted home page is the landing page

Date: 2026-12-31

## Status

Accepted. Adds to ADR 0042.

## Context

`archkeep.dev` opens the hosted viewer, whose home page was a box for a repo and twelve maps.
It never said that archkeep also holds code to rules, which is what sets it apart.

## Decision

- The home page of the hosted viewer is the landing page. There is no second site, so
  `archkeep.dev/owner/repo` and the page that explains it stay one service and one deploy.
- The headline is about the checker, and the picture beside it is the map. The motto, "Keep the
  architecture", is beside the logo and in the page's title. Lior chose that over making it the
  headline. The box for a repo
  stays in the first screen, since trying it is the fastest way to understand it.
- The page is `hosted/src/archkeep_hosted/site/home.html`, plain HTML with a few `$names` that
  `pages.py` fills in. It has no script, and the content security policy does not change.
- The pictures are the real viewer on `examples/shop`, in both themes, taken by
  `hosted/scripts/capture_home.py`. A test checks that the quoted output of `archkeep check`
  is what the check really prints.
- The site's own pages use four colours Lior picked: black, two browns (`#1f150c`, `#412d15`)
  and a cream (`#e1dcc9`). Dark mode is on pure black, light mode on lighter
  tints of the cream. The maps keep the viewer's colours.
- The demo video (ADR 0024) has its own band under the first screen, about 1000 px wide, where its
  captions can be read. It has music, so it never starts by itself, and it loads only when played.
- The page serves its own copy, `site/demo.mp4`, compressed to less than 4 MB. GitHub's raw files do
  not come as a video, and another host would need a place in the content security policy.

## Consequences

- Each new `demo.mp4` stays in the history that every clone downloads, unlike the README's GIF.
  Replace it when what it shows is wrong, not at every render.
- When the viewer or the shop looks different, someone has to run the script again. No test
  notices an old picture.
