# 34. A path inside a package means the package

Date: 2026-12-19

## Status

Accepted. Amends V13 and adds A16. Lifts two limitations: ADR 0013's "puts sibling source
roots on `sys.path` together", and for a package not yet imported, ADR 0015's "a namespace
package present at more than one location".

## Context

archview is about to meet people who have never run it. Their first command names a
folder, and two things went wrong with it.

**The folder was often a package, and archview read it as a project.** It looked for
packages inside `fastapi/` and asked which of `dependencies`, `middleware`, `openapi` and
`security` to draw. In `starlette/` it found one, `middleware`, and drew that as if it were
the whole. Of 229 packages installed on one machine, pointing at the package's folder
failed for 199, and the other 30 were drawn in part.

**A copy of mypy crashed with grimp's `NotATopLevelModule`.** grimp finds a package by
asking Python's import system, `importlib.util.find_spec`, which searches. An installed
mypy has `__init__.cpython-313-darwin.so` beside `__init__.py`, Python prefers the compiled
one, and grimp refuses a package whose origin is not an `__init__.py`. Deleting that one
file makes it work, so this is the whole cause. The same search had a quieter failure: a
checkout folder named `click` with no `__init__.py` was answered with the `click` installed
beside archview, and the viewer drew that instead.

## Decision

- **A path that is a package's folder means that package.** The package is the top-most
  one: while the parent has an `__init__.py` too, go up. The project is the folder the
  package is imported from, or the folder above it when that one is `src`. So
  `archview repo/src/shop` is `archview repo`, with the same file paths and the same rules.

- **A path deeper inside means the whole package, opened there.** Read alone,
  `shop/orders` would lose what its imports mean: `from shop.users import model` would be
  an outside package, and `from ..users` would point at nothing. So all of `shop` is read,
  `graph`, `cycles` and the viewer start at `shop.orders`, and a line on stderr says so.
  stdout stays clean for `--json`. `check`, `metrics` and the queries answer for the whole
  package, since rules and names belong to it.

- **A project's folder stays a project, though it has an `__init__.py`.** People leave one
  at the root of a repo, where the code still says `import app`. A folder is a project
  when it holds `pyproject.toml`, `setup.py`, `setup.cfg` or `.git`, when its own rules
  file says which package it is about, or when `--package` names one inside it. If such a
  folder holds no package, it is the package itself, as in a plugin repo cloned straight
  into place.

- **Rules found beside a package apply only if they are about it.** The `archview.toml`
  next to `tests/` rules the code it tests. `graph tests` ignores it, and `check tests` and
  `init tests` say so and stop, rather than judge one package by another's rules.

- **archview answers Python's question itself.** `extract/import_graph.py` puts a finder
  in front of Python's own that says where each package is. Nothing is searched, so a
  compiled `__init__`, a standard module or an installed package of the same name cannot
  win. The spec has no loader, so nothing there can run the analysed code (N2). It is the
  only module that calls grimp.

- **What cannot be read is one sentence and exit 2.** `ExtractionError`, which the
  TypeScript extractor already had, now covers Python too: a file that is not valid
  Python 3, one that cannot be decoded, a link to nowhere, and anything else grimp stops
  on. The file is named, with its line when there is one. Files are decoded once before
  grimp sees them, because its Rust code panics on one it cannot decode, and prints its
  own report to stderr. Pre-reading networkx's 579 files takes 15 ms.

- **A package whose name starts with an underscore is still not searched for.** pytest
  keeps its code in `_pytest`, so a checkout draws a near-empty `pytest`. Counting `_pytest`
  as a package would make every repo with one public and one private package ask which to
  draw, and those work today. Reading both as one would turn an outside name into a
  component nobody declared, and fail checks that pass (ADR 0015 decided this for any
  sibling found without configuration). Of the 229 packages, 3 have such a name, and two of
  those are shims. Naming one now works, `--package _pytest` or its folder, as does any
  other name the search skips, such as `tests`. A rules file can check the two together:
  `package = "pytest"` with `source_roots = ["src"]`.

## Rejected approaches

- **Reading a sub-folder alone.** It is the smaller diagram, but its imports are wrong.
- **Looking up the tree for a rules file.** `site-packages` inside a repo's `.venv` would
  find that repo's rules, which are about another package.
- **Adding a package finder to grimp's settings.** It is the direct way, but the settings
  are not in grimp's public API, and an installed archview takes whatever grimp is newest.
- **Deciding by what the code imports whether a root `__init__.py` is stray.** It would
  settle the folders that have no project file, at the cost of a rule nobody can predict.

## Consequences

- The viewer's address gains the place: `http://127.0.0.1:8765/#/shop.orders`.
- `init` on a package's folder writes the rules at the project, where `check` reads them.
- A repo root with a stray `__init__.py`, no project file and a name Python can import is
  now read as a package. `--package app` reads it the old way.
- One file grimp cannot read still stops the whole analysis. grimp has no way to leave a
  file out, and `exclude` applies after it has read everything.
- grimp knows fewer names for encodings than Python. `latin-1` is the common one, and the
  error says to write `iso-8859-1`. A rare one, such as `cp437`, still ends in a sentence
  and exit 2, with grimp's own report above it.
- The `ast` pass is a loop now. It recursed, so one expression of a few hundred terms
  stopped archview with a `RecursionError`.
- A namespace package split over folders (`google/cloud/storage`) is read from the first
  folder with an `__init__.py`, so its absolute imports of itself look like outside ones.
