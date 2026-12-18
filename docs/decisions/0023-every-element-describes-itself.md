# 23. Every box and line describes itself

Date: 2026-12-13

The pizzeria this names became `examples/shop` (ADR 0030).

## Status

Accepted. Adds V23.

## Context

One way to use archview with a coding agent: open the viewer in the agent's browser,
select a box or a line, and tell the agent something about it ("this dependency should
not exist"). The agent receives the element the person selected, and reads it through
its accessible name and attributes, as a screen reader would.

Until now a module's accessible name was the hover tooltip with its line breaks
flattened:

```
pizzeria.kitchen.stations.boxing I 1.00 · A 0.00 · D 0.00 · main sequence imports 2 · imported 0 · layer 0 click for source · shift-click for details
```

It mixes metric abbreviations, a layer number and mouse hints into one run-on line, so
the person reading the selection back in the chat could not tell at a glance what they
had picked. A line's name was set in `app.js` after drawing, with short names only, so
the agent could not tell `oven` in one package from `oven` in another.

## Decision

- `ui/describe.js` writes one sentence per box and per line. It has no DOM and has Node
  tests, like the other drawing modules.
  - A box: `oven (module pizzeria.kitchen.stations.oven): imports 1 component here; 2
    components here import it. In a cycle at this level. In the zone of pain.`
  - A line: `boxing imports dough: 1 import, breaks a rule
    (pizzeria.kitchen.stations.boxing → pizzeria.kitchen.stations.dough)`
- The short name comes first, as on screen, so a person reads the sentence. The full id
  follows, so the agent knows exactly which component or dependency it is.
- Counts come from the lines drawn in the view, so the sentence matches the picture.
  The metrics (I, A, D) stay in the hover card and the details panel; the zone is named
  only when it is one to worry about.
- `draw.js` writes the sentence as `aria-label` with `role="img"` on each `g.node` and
  `g.edge`, and as the line's `<title>` (its hover tooltip). `role="img"` makes the
  group one element in the accessibility tree, so the count text inside a line no
  longer shows as a separate "1". Lines also get `data-count` and `data-status`
  (`violation`, `in-cycle`, `abstract`, `type-checking`), and boxes `data-kind`, for
  scripts that read the markup.
- Exports carry the same labels, so an exported SVG reads well in a screen reader too.

## Consequences

- `app.js` no longer sets labels after drawing; the drawing is the single place they
  come from.
- A line's tooltip is longer than before, since it ends with the two full ids.
- Not covered: which rule a broken line breaks. The view payload marks a line as a
  violation but does not name the rule; adding the rule and its allowed list would let
  the sentence say "boxing may import only oven".
