# 50. The logo is a tower of blocks

Date: 2026-12-31

## Status

Accepted

## Context

Archkeep had no logo, only two joined boxes as the viewer's icon, which showed the map and
not the checker.

## Decision

- The logo is a castle keep in the shape of a capital A, built from separate blocks with
  gaps between them, like the boxes on the map, and one door: the allowed way in. Lior
  picked it over a square keep of blocks, a gate with a portcullis and a solid A.
- The door is the viewer's accent blue and the blocks its text colour, in both themes.
  It is not orange or red, which the viewer keeps for a broken rule and a cycle.
- `src/archkeep/ui/icon.svg` is the mark, and follows the reader's theme. The viewer and the
  hosted site both use it, as the page's icon and beside the name.
- `docs/images/logo-light.svg` and `logo-dark.svg` are the mark with the name, for the
  README and the link preview. The name is JetBrains Mono ExtraBold (SIL Open Font License),
  drawn as outlines, so no font is needed. The README links them by their full address, since
  PyPI shows it too.

## Consequences

- The mark is in three files. A change to its shape goes in all of them.
