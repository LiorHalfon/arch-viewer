# 40. A tangle is drawn in its main direction

Date: 2026-12-20

## Status

Accepted. Changes A8, V6, V7, V12, V17, V18, V22 and V23. Replaces the layering of ADR
0003. Amends ADR 0006 (the cycle hint), ADR 0017 (what Graphviz lays out, and where moved
boxes are kept) and ADR 0025 (the colour of a planned line in a cycle).

## Context

A tangle is a group of boxes that import each other in circles (a strongly connected
component). ADR 0003 gave all its boxes one row and drew every line between them in red. A
big tangle was then one very wide row, and the page shrank to fit it until no name could
be read.

On 2026-12-20 we tried archview on 20 public Python repos. 15 gave a correct map, and only
about 7 could be read on opening. On django the names were 4.7 px high, and 112 of the 118
lines were red.

A8 had asked for more from the start: take out a good-enough set of the lines that cause
the cycles, and rank the rest. ADR 0003 put that off.

## Decision

### One order for each tangle

`model/flow.py` looks for a top-to-bottom order of a tangle's boxes that leaves few imports
pointing up. It works in stages, and no stage changes what an earlier one settled:

1. Imports that run decide the order.
2. Imports for type checking alone (`TYPE_CHECKING`, `import type`) come next. Such a line
   goes up only when it closes a loop with the lines that already point down.
3. Imports that a plan adds (ADR 0025) come last, by the same rule.

A line with several imports counts with its strongest kind.

- **The search is good, not perfect.** Finding the best order is NP-hard. archview builds
  one order, then moves one box at a time until no move helps. After that, a line that
  points up without closing a loop is turned back down. So every line that still points up
  closes a loop.
- **On a tie the names decide.** When two boxes import each other equally, the line whose
  two names sort first goes up. The same code always gives the same map (N1).
- **A box's row is its depth along the lines that point down.** The boxes of a tangle no
  longer share one row.
- **In a workspace view the order is between packages.** A line to a published component
  (ADR 0013) is marked as the line between the two packages is, and the component stays in
  its package's row.

### Red means against the flow

- Only a line that points up is red. The other lines of a tangle look like any other line.
  A line that also breaks a rule is orange and dashed, on the page and in an SVG or PNG.
- The boxes of a tangle keep their red names and outlines, and the header keeps its cycle
  count. The note under the map says how many lines of a tangle go up, when it has more than
  two boxes. Cycles stay impossible to miss (V6), and what counts as a cycle does not change.
- A planned line that closes a loop is the red one, and the code's own lines stay grey. The
  other planned lines of that loop stay purple.

### A big map hides the implied lines

A line is **implied** when a longer chain of lines that point down already connects the
same two boxes. The **main lines** point down and are not implied.

- A view of 30 lines or fewer draws all of them. A bigger one hides the implied lines. In
  the trial, uvicorn with 29 lines read well with all of them and httpx with 57 did not.
- Some lines are never hidden: a red line, a line that breaks a rule, a line with an import
  that a plan adds or removes, and the line whose panel is open.
- A hidden line comes back while it is part of a focus: pointing at a box, a pinned focus, a
  loop in the cycles panel or a group picked in the legend.
- The page says what it leaves out. The header reads
  `18 boxes · 118 dependencies, 71 hidden · 1 cycle`, and "71 hidden" is a button that draws
  them all. At a phone's width the header has no numbers (V22), so the strip under the map
  says it, with a button of its own. "Show every line" in the View menu is the same option.

### The main lines place the boxes

- The `dot` in a view's data is the layout alone: boxes, rows and main lines, with no counts
  and no marks on the lines. The page then has `neato` route every line around the placed
  boxes, as ADR 0017 did after a drag. Showing or hiding lines never moves a box.
- Past 100 boxes, or when routing fails, a main line keeps its route from the first layout
  and the other lines are straight.
- Graphviz no longer places the counts, so the page does. A count sits beside the middle of
  its line. When a box or another count would cover it, it takes another place beside its
  line. The lines that are never hidden place theirs first.
- Two boxes that import each other get their two lines side by side.

### The exports for reading as data keep every line

- DOT, Mermaid and `archview graph --json` list every line. People and scripts read them as
  data, where a missing line would mean a missing import. DOT and Mermaid draw only the
  lines against the flow in red.
- In the JSON each line says whether it is `against` the flow and whether it is a `main`
  line. `in_cycle` keeps its meaning.
- SVG and PNG are the picture on screen. When lines are hidden, small print below it says
  how many: `71 of 118 dependencies not drawn`.

### `check` uses the same order

The hint of a broken cycle used to name the thinnest line of the tangle. It now names the
thinnest of the lines against the flow: `to break the cycle, start with X -> Y (1 import)`.
When `check` fails, and its exit codes, do not change.

Given the same boxes and the same imports, the line it names is one that goes up on the
page. The two can still disagree, because they can look at different graphs:

- `check` groups the code by `[archview.components]`, and the page by package.
- `check` counts the project's own `__init__` as a component when it imports or is imported.
- `check` leaves out excepted imports, and type-only ones when the rules say so.
- The page leaves out tests when Hide tests is on.
- `check` uses the component names of the rules file, and the page the packages' own. When
  two lines are equally good to cut, the names decide, so `check` can pick the other one.

Making them one graph is a bigger change, and nobody has asked for it.

## Approaches considered

The height of the names on opening, in px, on a page of 1400 x 880. These are the numbers of
a trial on saved maps of the repos, measured before the code was built:

| Repo | Before | Main and red lines | Lines drawn |
|---|---|---|---|
| django | 4.7 | 10.2 | 47 of 118 |
| fastapi | 6.6 | 13.7 | 37 of 79 |
| flask | 7.9 | 14.3 | 31 of 56 |
| pydantic | 6.0 | 11.1 | 38 of 80 |
| sqlalchemy | 5.8 | 12.2 | 33 of 85 |
| yt-dlp | 4.9 | 13.5 | 34 of 81 |
| pandas | 7.2 | 12.2 | 34 of 90 |
| black | 7.8 | 15.9 | 26 of 50 |
| requests | 9.8 | 14.4 | 30 of 65 |
| httpx | 8.9 | 13.0 | 24 of 57 |
| scrapy | 2.8 | 7.8 | 87 of 186 |
| mypy | 2.8 | 3.9 | 229 of 826 |

- **The same boxes, with the implied lines drawn faintly.** Nothing is hidden, but django
  still looked busy.
- **Ranking the tangle and still laying out every line.** django's names came out at 3.2 px,
  smaller than before. The number of lines is what spreads the boxes.
- **Wrapping the long row into rows of five.** Too small for the same reason.

## Consequences

- `layer` in the JSON, and in the text of `archview graph`, has new numbers in a view with a
  tangle.
- The cycle hint has a new sentence, for anyone who matches its text.
- The `dot` of `/api/view` is no longer the DOT export. `/api/export?format=dot` gives that,
  written the first time someone asks for it.
- Moved boxes are kept in the browser under `archview.layout.v2`. Places saved under the old
  name belong to the old layout, so each view starts from the new one once.
- This repo has no changelog, so the notes of the next release, 0.10.0, have to say four
  things: the new numbers in `layer`, the new sentence of the cycle hint, what the `dot` of
  `/api/view` is now, and that boxes moved by hand lose their places once.
- A map with very many boxes stays too dense: in the trial, mypy with 119 boxes only went
  from 2.8 to 3.9 px. That needs grouping, which is separate work.
- The red lines are where an order with few of them puts them, and another order can be just
  as good. The cycles panel says so. Which import to give up is still the human's choice.
