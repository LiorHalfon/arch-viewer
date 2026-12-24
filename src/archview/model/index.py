"""Where things are in a model, so that a view reads what is inside its package and not the
whole project (requirement A14).

A project has as many views as packages, so a view that went through every import would
cost packages times imports. The index goes through them once, and each import then waits
at the one package whose view draws it.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from archview.model.graph import ExtractionWarning, Import, Model, Node
from archview.model.names import ancestors, meeting_point


@dataclass(frozen=True, slots=True)
class Index:
    """What a model holds, by the name to look under. A name with nothing is left out, and
    everything keeps the model's order."""

    nodes: dict[str, Node]
    external: frozenset[str]
    """The third-party packages."""
    children: dict[str, tuple[Node, ...]]
    """The nodes directly in a package."""
    files: dict[str, tuple[Node, ...]]
    """The nodes that have a file, at a name or anywhere below it."""
    names: dict[str, tuple[str, ...]]
    """The project's own names at a name or anywhere below it."""
    between: dict[str, tuple[Import, ...]]
    """The imports from one child of a package to another, or to and from the package's own
    file. Each import is under one name only: the last package that holds both its ends."""
    outside: dict[str, tuple[Import, ...]]
    """The imports of third-party packages, made at a name or anywhere below it."""
    made_by: dict[str, tuple[Import, ...]]
    """The imports a module makes."""
    reaching: dict[str, tuple[Import, ...]]
    """The imports of a module."""
    warnings: dict[str, tuple[ExtractionWarning, ...]]
    """The warnings about a module."""


def index_of(model: Model) -> Index:
    """The index of `model`, built the first time it is asked for."""
    return model.derived(_build)


def own_modules(model: Model, package: str) -> frozenset[str]:
    """The modules directly in `package`, not in a sub-package of it (issue #25)."""
    children = index_of(model).children.get(package, ())
    return frozenset(n.id for n in children if n.kind == "module")


def _build(model: Model) -> Index:
    external = frozenset(n.id for n in model.nodes if n.kind == "external")
    return Index(
        nodes={n.id: n for n in model.nodes},
        external=external,
        children=_under((n.parent, n) for n in model.nodes),
        files=_under(_files(model)),
        names=_under(_names(model, external)),
        between=_under(_between(model, external)),
        outside=_under(_outside(model, external)),
        made_by=_under((i.importer, i) for i in model.imports),
        reaching=_under((i.imported, i) for i in model.imports),
        warnings=_under((w.module, w) for w in model.warnings),
    )


def _files(model: Model) -> Iterator[tuple[str, Node]]:
    for node in model.nodes:
        if node.file is not None:
            yield from ((a, node) for a in ancestors(node.id, model.separator))


def _names(model: Model, external: frozenset[str]) -> Iterator[tuple[str, str]]:
    for node in model.nodes:
        if node.id not in external:
            yield from ((a, node.id) for a in ancestors(node.id, model.separator))


def _between(model: Model, external: frozenset[str]) -> Iterator[tuple[str | None, Import]]:
    for imp in model.imports:
        if imp.imported not in external:
            yield meeting_point(imp.importer, imp.imported, model.separator), imp


def _outside(model: Model, external: frozenset[str]) -> Iterator[tuple[str, Import]]:
    for imp in model.imports:
        if imp.imported in external:
            yield from ((a, imp) for a in ancestors(imp.importer, model.separator))


def _under[T](found: Iterable[tuple[str | None, T]]) -> dict[str, tuple[T, ...]]:
    """Each thing under its name; a thing with no name is left out."""
    grouped: dict[str, list[T]] = defaultdict(list)
    for name, thing in found:
        if name is not None:
            grouped[name].append(thing)
    return {name: tuple(things) for name, things in grouped.items()}
