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
- The headline is about the checker, and the picture beside it is the map. The box for a repo
  stays in the first screen, since trying it is the fastest way to understand it.
- The page is `hosted/src/archkeep_hosted/site/home.html`, plain HTML with a few `$names` that
  `pages.py` fills in. It has no script, and the content security policy does not change.
- The pictures are the real viewer on `examples/shop`, in both themes, taken by
  `hosted/scripts/capture_home.py`. A test checks that the quoted output of `archkeep check`
  is what the check really prints.
- The site's own pages are black, white and grey, on pure black in dark mode. Lior did not want
  the blue. The maps keep the viewer's colours, so on the page the colour is in the maps.

## Consequences

- When the viewer or the shop looks different, someone has to run the script again. No test
  notices an old picture.
