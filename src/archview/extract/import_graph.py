"""The import graph of one or more packages: the only place that calls grimp.

grimp finds a package by asking Python's import system, which searches. This module
answers for the packages it is given instead, so what is read is the folder the caller
named, whatever else on the machine has that name (ADR 0034). Whatever grimp cannot read
comes back as one sentence, an `ExtractionError`.
"""

from __future__ import annotations

import os
import re
import sys
import tokenize
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from importlib.machinery import ModuleSpec
from pathlib import Path

import grimp
from grimp.exceptions import SourceSyntaxError

from archview.extract.errors import ExtractionError

CODING = re.compile(rb"^[ \t\f]*#.*?coding[:=][ \t]*([-\w.]+)")  # PEP 263
# Names for latin-1 and UTF-8 that Python knows and grimp does not. Other such names exist
# (`cp437`); a file that uses one is stopped by grimp, less clearly.
ONLY_PYTHON = re.compile(r"(iso[-_])?latin[-_]1|utf_8|utf[-_]8[-_].+", re.IGNORECASE)
QUOTED = 80  # characters of a broken line shown in an error


def import_graph(roots: Mapping[str, Path]) -> grimp.ImportGraph:
    """One graph over every package in `roots`, a `{package name: source root}`."""
    for name, root in sorted(roots.items()):
        for file in _source_files(root / name):
            _require_readable(file)
    with _located(roots), _unimported(roots):
        try:
            return grimp.build_graph(*sorted(roots), include_external_packages=True, cache_dir=None)
        except SourceSyntaxError as error:
            raise ExtractionError(
                f"{error.filename}, line {error.lineno or '?'}, is not valid Python 3: "
                f"{_quoted(error.text)}"
            ) from error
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


def _source_files(package: Path) -> Iterator[Path]:
    """The files grimp will read, by its own rules: no folder an import cannot name, and
    inside a package none without an `__init__.py`. It follows links; a folder reached
    twice is listed once."""
    regular: set[Path] = set()
    seen: set[str] = set()
    for directory, subdirs, files in os.walk(package, followlinks=True):
        here, real = Path(directory), os.path.realpath(directory)
        if real in seen or ("__init__.py" not in files and here.parent in regular):
            subdirs.clear()
            continue
        seen.add(real)
        if "__init__.py" in files:
            regular.add(here)
        subdirs[:] = [name for name in subdirs if name.isidentifier()]
        yield from (here / name for name in sorted(files) if _is_module(name))


def _is_module(name: str) -> bool:
    return name.endswith(".py") and name.count(".") == 1 and name != ".py"


def _require_readable(file: Path) -> None:
    """Raise for a file grimp would panic on: its Rust prints a report of its own to
    stderr before Python hears of it, so this looks first."""
    try:
        with file.open("rb") as source:
            encoding, first_lines = tokenize.detect_encoding(source.readline)
        file.read_text(encoding)
    except OSError as error:
        raise ExtractionError(f"cannot read {file}: {error.strerror}") from None
    except (SyntaxError, UnicodeDecodeError):
        raise ExtractionError(
            f"{file} is not UTF-8, and names no other encoding that fits"
        ) from None
    named = next((found[1].decode() for line in first_lines if (found := CODING.match(line))), None)
    if named and ONLY_PYTHON.fullmatch(named):
        raise ExtractionError(
            f"{file} calls its encoding {named}, a name archview cannot read; "
            f"{encoding} is the same one"
        )


def _quoted(line: str | None) -> str:
    """A line of the analysed code, safe to print: no control characters, not too long."""
    return "".join(c for c in (line or "").strip() if c.isprintable())[:QUOTED]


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
