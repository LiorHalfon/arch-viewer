# Use the viewer

```bash
archkeep serve --watch    # browser viewer, redraws when files change
archkeep graph --mermaid  # paste into a PR description
archkeep metrics          # Ca, Ce, I, A, D and zone per component
```

## Reading the diagram

- **Line width** follows the number of imports.
- **Red lines** are the imports that go against the flow. When boxes import each other in a
  circle, archkeep looks for an order that leaves few imports going up, and only those are
  red. The boxes of a cycle have red names.
- **Dashed orange lines** break a rule.
- **Hidden lines.** A view of more than 30 lines hides each one that a longer chain of
  imports already makes. It always draws red lines, broken rules and what a plan changes.
  The header says how many are hidden: click that, or View → Show every line, to draw them
  all.
- **Colour by** (the legend's buttons, or View → Colour by) colours the boxes by their role
  in the current view, by instability, by zone, or not at all. The legend counts the boxes
  in each class. Click a class to pick them out, and press Esc to clear. Under Instability
  or Zone, a link opens a panel that plots the boxes and explains the numbers.
  [Metrics](../metrics.md) is the longer version.

## Finding your way

- **Point at a box** to see all of its lines and its numbers. What it imports turns blue,
  and what imports it turns violet.
- **Press `/`** to find any package or module by name and open the level that draws it.
- **Click the cycle count** at the top, or a cycle in the list below the diagram, to break
  each cycle into its loops, shortest first, with the imports along each one. Hover a loop
  to light it up, click to keep it lit, or use **Highlight all**.
- **Press `?`** for every shortcut.

## Moving around

- **Pan** by scrolling, with the wheel or two fingers. You can also drag the background,
  hold Space and drag anywhere, or drag with the middle button.
- **Zoom** with Cmd or Ctrl and the wheel, or a pinch. Cmd/Ctrl + and − zoom, and Cmd/Ctrl 0
  fits the diagram (Ctrl off a Mac).
- **Drag a box** to move it. Graphviz routes the lines again when you let go. Your browser
  keeps the layout for that view, nothing is written into the repo, and **Reset layout**
  puts Graphviz's back.
- **Resize the side panel** from its left edge. The browser keeps the width, and a
  double-click on the edge restores the default.

## Exporting

**Export → SVG or PNG** saves the view with your layout and colours, on a light background,
with a legend. When lines are hidden, the picture says how many. **Mermaid and DOT** always
list every line.
