# 46. Instability counts the whole project, at every level

Date: 2026-12-24

## Status

Accepted. Amends the metrics of ADR 0008, and those of a nested rules file (ADR 0016).

## Context

Instability is I = Ce ÷ (Ca + Ce), from the modules outside a component that it imports and
that import it. "Outside" meant three things. In `archview metrics` it was the rest of the
project. In a view it was the other boxes on screen. In a rules file inside a package it was
the other components of that package.

At the project's top level the three are the same. Further down they are not. A file deep in
the tree mostly imports, and is imported by, code outside its own package, and none of that
counted. In a real backend, 483 of the 543 boxes below the top level showed an instability
that was not the project's, and 255 sat in the wrong zone. One file that imports 11 modules
and is imported by 10 showed I = 0.00.

The same backend has six nested rules files with 56 components. 48 of them had the wrong
counts and 13 the wrong zone, so `fail_on_zones` there would have failed the wrong ones.

The viewer's own help text and `docs/metrics.md` both said that the whole project counts.

## Decision

- **Ca and Ce count the modules outside in the whole project,** for a box at any level and
  for a component of any rules file. Third-party packages still do not count.
- **Each box in a view carries `ca` and `ce`,** and the details panel says them next to the
  instability: "imports 11 modules, imported by 10, in the whole project". The metrics table
  has them as its Ca and Ce columns, in place of the view's own "In" and "Out": those read
  as if instability came from them, and it does not.
- **A workspace's top level keeps "In" and "Out".** An import from one package into another
  names the package, not always the module, so its modules cannot be counted, and packages
  have no instability to explain.
- **`fan_in`, `fan_out`, the lines and the roles stay about the view.** They describe what
  is on screen, and "entry point" still means that nothing here imports it.
- **A nested rules file still judges only the imports between its own components.** The rest
  of the project changes their metrics, and adds no other kind of problem.
- "Hide tests" hides them from the viewer's count too, as before.

## Consequences

- A box keeps its numbers wherever it is drawn, and a box with no lines in its view is
  "no dependencies" only when nothing in the project connects to it.
- A box can show no lines and still have an instability. The panel's sentence is there for
  that.
- Drawing a package also reads the imports that reach into it from elsewhere. It still does
  not read the rest of the project (`tests/test_view_work.py`).
- A check can fail where it passed, or pass where it failed, with no change to the code, if a
  nested rules file sets `fail_on_zones`.
- Not covered: `check` leaves out an import that an exception exempts, and the modules of an
  `ignored` component. The viewer counts both, at every level, as it did before.

## For the notes of the next release

This repo has no changelog, and the generated notes only list pull requests. Paste this above
them. It covers ADRs 0045 and 0048 too.

> ### The metrics are counted differently
>
> Abstractness, instability and the zones can change with no change to your code.
>
> - Abstractness is now the share of a component's public classes, interfaces and functions
>   that are abstract. One interface used to make its whole file count as abstract, so most
>   components get a lower number.
> - Exceptions and plain data do not count, such as a dataclass with no public method or a
>   TypeScript interface with no function in it. A component with nothing else in it has no
>   abstractness, no distance and no zone. The zone reads `unmeasured`.
> - Instability now counts the whole project at every level. Inside a package, the viewer
>   used to count only the boxes on screen, and a nested rules file only its own components.
>   The viewer's metrics table shows the two counts it comes from, Ca and Ce, in place of "In"
>   and "Out".
>
> **If you set `fail_on_zones`, `archview check` can fail where it passed before.** Run it
> once after upgrading. For a component you accept as it is, add it to `ignore` under
> `[archview.metrics]`, or run `archview check --update-baseline` to accept every problem it
> reports now.
>
> If you read archview's JSON: the model is schema 6, where `definitions` and `abstractions`
> on each node replace `abstract` and `bare`. The boxes of a view have two new fields, `ca`
> and `ce`. `abstractness` can now be `null`, and `zone` can be `unmeasured`.
