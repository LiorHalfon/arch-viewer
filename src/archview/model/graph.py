"""The language-agnostic model: a tree of nodes plus the imports between them.

Nothing in here knows about Python; an extractor for another language produces
the same shapes (requirement A13).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

Kind = Literal["package", "module", "external"]
# What a line in a view or a rule connects: the importing name, then the imported one.
Pair = tuple[str, str]


def all_abstract(abstractions: int, definitions: int) -> bool:
    """Whether a module or a box counts as abstract: it defines something, and nothing in
    it is concrete."""
    return 0 < definitions == abstractions


@dataclass(frozen=True, slots=True)
class Node:
    """One package or module, or an external package squashed into one node.

    `parent` is None for the project root and for externals. `definitions` counts the
    public classes, interfaces and functions in the file, and `abstractions` how many of
    them are interfaces or abstract classes (A9, ADR 0045). Data and exceptions are in
    neither (ADR 0048).
    """

    id: str
    parent: str | None
    kind: Kind
    file: str | None = None
    definitions: int = 0
    abstractions: int = 0

    @property
    def abstract(self) -> bool:
        """Everything it defines is an abstraction for other code to depend on."""
        return all_abstract(self.abstractions, self.definitions)


@dataclass(frozen=True, slots=True)
class Import:
    """One import statement, attributed to the module that contains it."""

    importer: str
    imported: str
    file: str
    line: int
    text: str
    type_checking: bool = False
    lazy: bool = False
    resolved: str | None = None
    """The exact module or file this import reaches, before the extractor squashes an
    external target to its package name. None when the extractor cannot resolve it -
    grimp squashes every external import, so Python leaves this unset and a workspace
    resolves its cross-package imports separately (ADR 0013)."""


UNREADABLE_FILE = "unreadable_file"


@dataclass(frozen=True, slots=True)
class ExtractionWarning:
    """Something the extractor saw but could not turn into an import (A5), or a whole file
    it could not read (A16): `target` then says why."""

    kind: str
    module: str
    file: str
    line: int
    text: str
    target: str | None = None


@dataclass(frozen=True, slots=True)
class Model:
    """Everything an extractor produces; every view is derived from this.

    `separator` splits a node id into its ancestors: '.' for Python, '/' for TypeScript.
    """

    project: str
    nodes: tuple[Node, ...]
    imports: tuple[Import, ...]
    language: str = "python"
    warnings: tuple[ExtractionWarning, ...] = ()
    separator: str = "."
    _derived: dict[Callable[[Model], Any], Any] = field(
        default_factory=dict, init=False, repr=False, compare=False
    )

    def derived[T](self, build: Callable[[Model], T]) -> T:
        """`build(self)`, worked out once and kept. A model never changes, so neither does
        what follows from it; a model made from this one with `replace` starts with nothing."""
        if build not in self._derived:
            self._derived[build] = build(self)
        return self._derived[build]

    @property
    def unread(self) -> tuple[ExtractionWarning, ...]:
        """The files that could not be read: in the model, with none of their imports."""
        return tuple(w for w in self.warnings if w.kind == UNREADABLE_FILE)
