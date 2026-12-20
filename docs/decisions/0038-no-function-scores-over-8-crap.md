# 38. No Python function scores over 8 CRAP

Date: 2026-12-20

## Status

Accepted. Amends N6. Moves what ADR 0012 put in `rules/check.py`.

## Context

CI held the code to formatting, lint, types, 95% coverage and archview's own rules. None of
them sees one function grow. 66 Python functions had passed all of them while being either
long and branchy or barely tested. The worst, the function behind every notice of `check`,
had 36 paths through it, and `rules/check.py` had grown to about 1,200 lines.

CRAP (change risk anti-patterns) puts the two in one number per function:

    complexity² × (1 − coverage)³ + complexity

A fully tested function scores its complexity. An untested one scores far more.

## Decision

- **8 at most, for every Python function**, checked by `scripts/crap.py` in CI after the
  tests. A function with more than 8 paths has to be split. One with fewer needs tests: 51%
  coverage is enough at complexity 5, and 8 needs all of it.

- **radon counts the complexity and coverage.py the coverage**, of lines and branches, from
  the test run CI makes anyway. radon (MIT) is a dev dependency. It counts each `and`, `or`,
  comprehension and conditional expression, so a dense line scores like the loop it stands
  for. It scores a nested function on its own.

- **An exception is written in `pyproject.toml`, with its own limit and a reason**:

  ```toml
  [tool.crap.exceptions]
  "src/archview/rules/config.py _tables" = { max = 10, reason = "..." }
  ```

  The check fails on one without a reason, and on one that no function needs any more. There
  are none today.

- **`rules/check.py` is four modules.** `report.py` is what a check found, as plain data.
  `edges.py` groups the imports by component. `notices.py` says what was not checked or does
  nothing, one function per kind. `check.py` holds the imports against the rules. What renders
  or overlays a report imports `report.py` alone.

## Rejected approaches

- **ruff's complexity rule (C901).** It needs no new dependency, but it does not know
  coverage, so a short untested function passes. It also does not count `and` and `or`, which
  is where much of the branching was.
- **pytest-crap**, which measures the same thing with radon inside pytest. The script is
  about 130 lines, reads coverage CI already has, and makes an exception carry its reason.
- **[crap4py](https://github.com/gabadi/crap4py)**, which counts as radon does and finds the
  same 66 functions. Its limit lets more through: a file missing from the coverage report
  never fails, and a function without branches counts as fully covered, run or not. Functions
  that share a name in one file get one complexity. It has no exceptions.
- **[crapper](https://github.com/unclebob/crapper)**, Uncle Bob's own, for seven languages. It
  leaves out a comprehension without an `if` and adds a nested function to the one around it,
  which finds 40 of the 66. It has no exceptions, and no release to pin. It also reads
  JavaScript, so it is the first thing to try there.

  Both were compared by reading their code and applying their rules to this repo, not by
  running them.
- **A baseline of today's functions, as `archview check` has.** It was the plan while 66
  functions were over. With none left, there is nothing to put in it.

## Consequences

- The check reads the last test run, so `uv run pytest --cov` comes first. Without one it
  exits 2 and says so. After a run of some of the tests, it reports functions the others
  cover.
- 36 functions score exactly 8. A new branch in one of them means splitting it.
- The viewer's JavaScript is not measured yet. About 98 of its functions are over 8.
