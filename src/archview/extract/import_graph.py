"""The import graph of one or more packages: the only place that calls grimp.

grimp finds a package by asking Python's import system, which searches. This module
answers for the packages it is given instead, so what is read is the folder the caller
named, whatever else on the machine has that name (ADR 0034). A file grimp cannot read is
left out and reported (`extract/readable.py`); anything else that stops it comes back as one
sentence, an `ExtractionError`.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping
from contextlib import contextmanager
from importlib.machinery import ModuleSpec
from pathlib import Path

import grimp
from grimp.exceptions import SourceSyntaxError

from archview.extract.errors import ExtractionError
from archview.extract.readable import Sources, Unread


def import_graph(roots: Mapping[str, Path]) -> tuple[grimp.ImportGraph, tuple[Unread, ...]]:
    """One graph over every package in `roots`, a `{package name: source root}`, and the
    files that had to be left out of it."""
    with Sources(roots) as sources:
        while True:
            try:
                return _build(sources.roots), sources.unread
            except SourceSyntaxError as error:
                line, text = max(error.lineno or 1, 1), error.text or ""
                sources.leave_out(Path(error.filename), line, text, "not valid Python 3")


def _build(roots: Mapping[str, Path]) -> grimp.ImportGraph:
    with _located(roots), _unimported(roots):
        try:
            return grimp.build_graph(*sorted(roots), include_external_packages=True, cache_dir=None)
        except SourceSyntaxError:
            raise
        except BaseException as error:
            if not _is_failure(error):
                raise
            raise ExtractionError(
                f"the imports of {', '.join(sorted(roots))} could not be read: "
                f"{type(error).__name__}: {error}"
            ) from error


def _is_failure(error: BaseException) -> bool:
    """A panic in grimp's Rust is a `BaseException` that no module exports; Ctrl+C and an
    exit are the ones to let through."""
    return isinstance(error, Exception) or type(error).__name__ == "PanicException"


class _Located:
    """An import finder that knows where each package in `roots` is.

    Python's own finders search: they prefer a compiled `__init__` to its source, a built-in
    module or an installed package to a folder with no `__init__.py`, and they merge every
    such folder of one name. The spec says only where the folder is. It has no loader, so
    nothing here can run the analysed code (N2).
    """

    def __init__(self, roots: Mapping[str, Path]):
        self.roots = roots

    def find_spec(self, name: str, path=None, target=None) -> ModuleSpec | None:
        if name not in self.roots:
            return None
        spec = ModuleSpec(name, None, is_package=True)
        spec.submodule_search_locations = [str(self.roots[name] / name)]
        return spec


@contextmanager
def _located(roots: Mapping[str, Path]):
    """Answer for `roots` ahead of every other import finder, for the resolution only."""
    finder = _Located(roots)
    sys.meta_path.insert(0, finder)
    try:
        yield
    finally:
        sys.meta_path.remove(finder)


@contextmanager
def _unimported(roots: Mapping[str, Path]):
    """Evict a name from `sys.modules` for the resolution only, when it is already
    imported from somewhere other than the root about to be graphed.

    Grimp locates each top-level package with `importlib.util.find_spec`, which
    returns an already-imported module's cached spec without asking any finder
    at all. A process that has ever imported a same-named module from elsewhere -
    this project's own test suite is itself a package called `tests`, so analysing
    a project with a member or extra root also named `tests` (issue #10's own
    example) hits this in this very process - would otherwise silently resolve
    against the wrong package. Checking for a mismatch first, rather than evicting
    every graphed name unconditionally, means a name already imported from exactly
    the root we are about to graph it from - this project's own `archview` package,
    self-checking itself - is never touched at all.
    """
    saved = {
        name: sys.modules[name]
        for name, root in roots.items()
        if name in sys.modules and _elsewhere(sys.modules[name], root, name)
    }
    for name in saved:
        del sys.modules[name]
    try:
        yield
    finally:
        sys.modules.update(saved)


def _elsewhere(module, root: Path, name: str) -> bool:
    """True if `module` (already imported as `name`) was not loaded from `root`.

    `__path__` is a foreign package's own data - nothing enforces that every entry
    is a `str` or `os.PathLike`, so `Path()` is not safe to call on all of them
    unguarded. An entry of neither type is treated as not a match, the safe
    direction here: it still lets a real collision evict, and simply cannot rule
    the entry in as the expected root either.
    """
    paths = getattr(module, "__path__", None)
    if not paths:
        return True
    expected = (root / name).resolve()
    return not any(Path(p).resolve() == expected for p in paths if isinstance(p, str | os.PathLike))
