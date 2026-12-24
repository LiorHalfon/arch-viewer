"""What archview knows about each language, apart from how its imports are read (ADR 0047).

Plain data, one entry per language. Code that has to treat languages differently reads the
fact it needs from here, so a new language is an entry in `LANGUAGES` and never one more
branch. How its imports are read is an extractor's job (`extract/extractor.py`).
"""

from __future__ import annotations

import sys
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Language:
    """One language. Only what has no default must be given."""

    name: str  # as `--language`, the rules file and the model JSON write it
    suffixes: tuple[str, ...]  # the files `serve --watch` watches
    test_names: tuple[str, ...]  # what Hide tests hides, as patterns on module ids
    marker: str | None = None  # the file at a repo's root that means it is this language
    # What a module's file has that its id does not: `a.b` is `a/b.py`. Empty when an id
    # is the file's path and keeps the extension, as TypeScript's does.
    module_suffix: str = ""
    package_file: str | None = None  # the file that is a package itself, if any
    # The standard library's top-level names. The extractor drops those imports, so a rule
    # that names one could never fire and is refused.
    stdlib: frozenset[str] = frozenset()


PYTHON = Language(
    name="python",
    suffixes=(".py",),
    test_names=("**.tests", "**.test", "**.test_*", "**.*_test", "**.*_tests", "**.conftest"),
    module_suffix=".py",
    package_file="__init__.py",
    stdlib=frozenset(sys.stdlib_module_names) | {"__future__"},
)

TYPESCRIPT = Language(
    name="typescript",
    suffixes=(".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs", ".json"),
    test_names=(
        "**/*.test.*",
        "**/*.spec.*",
        "**/*.e2e.*",
        "**/__tests__",
        "**/__mocks__",
        "**/test",
        "**/tests",
        "**/e2e",
    ),
    marker="tsconfig.json",
)

DEFAULT = PYTHON  # a repo that no marker, flag or rules file says anything about

LANGUAGES = {language.name: language for language in (PYTHON, TYPESCRIPT)}


def markers() -> dict[str, str]:
    """The file that marks a repo as each language, for the languages that have one."""
    return {name: found.marker for name, found in LANGUAGES.items() if found.marker}
