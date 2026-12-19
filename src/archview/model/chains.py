"""The chains of imports that lead from one place to another (ADR 0035).

`api` may import no module of `db` and still depend on it: `api` imports `billing`, and
`billing` imports `db`. `archview why` shows such a chain, and a `forbidden` rule with
`indirect = true` fails on it, so both ask here.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable

from archview.model.graph import Import

Chain = tuple[Import, ...]
Place = Callable[[str], bool]  # whether a module, given its name, is in a place


def import_key(imp: Import) -> tuple[str, int, str, str]:
    return (imp.file, imp.line, imp.importer, imp.imported)


def chains(imports: Iterable[Import], source: Place, target: Place) -> tuple[Chain, ...]:
    """The shortest chain from each import that leaves `source` and leads to `target`.
    Shortest first, then by name.

    A chain has two imports or more: an import straight into `target` is none. It never
    passes through either end, as that chain would only repeat a shorter one.
    """
    ordered = sorted(imports, key=import_key)
    inside, reached = _ends(ordered, source, target)
    onward = _onward(_outside(ordered, inside), reached)
    found = []
    for imp in ordered:
        if imp.importer in inside and imp.imported in onward:
            chain = [imp]
            while (step := onward.get(chain[-1].imported)) is not None:
                chain.append(step)
            found.append(tuple(chain))
    return tuple(sorted(found, key=_shortest_first))


def runtime_first(imports: Iterable[Import], source: Place, target: Place) -> tuple[Chain, ...]:
    """`chains`, but an import that leads there at runtime shows the shortest chain that
    does, even when one that only a type checker sees is shorter. Those go last."""
    every = tuple(imports)
    found = chains(every, source, target)
    if any(type_only(c) for c in found):
        runtime = chains([i for i in every if not i.type_checking], source, target)
        real = {c[0]: c for c in runtime}
        found = tuple(sorted((real.get(c[0], c) for c in found), key=_shortest_first))
    return tuple(sorted(found, key=type_only))


def type_only(chain: Chain) -> bool:
    """Whether a step is an import only a type checker sees, so nothing follows the chain
    when the code runs."""
    return any(i.type_checking for i in chain)


def on_the_way(imports: Iterable[Import], source: Place, target: Place) -> set[Import]:
    """Every import on some way from `source` to `target` through other code, the
    shortest way or not: what an exception must name to cut one."""
    ordered = sorted(imports, key=import_key)
    inside, reached = _ends(ordered, source, target)
    between = _outside(ordered, inside)
    onward = _onward(between, reached)
    starts = [i for i in ordered if i.importer in inside and i.imported in onward]
    visited = _visited(between, {i.imported for i in starts}, reached)
    steps = [i for i in between if i.importer in visited and i.imported in onward.keys() | reached]
    return {*starts, *steps}


def _ends(imports: list[Import], source: Place, target: Place) -> tuple[set[str], set[str]]:
    """The modules of both ends. One that is in both belongs to `source`."""
    modules = {name for i in imports for name in (i.importer, i.imported)}
    inside = {m for m in modules if source(m)}
    return inside, {m for m in modules if target(m)} - inside


def _outside(imports: list[Import], inside: set[str]) -> list[Import]:
    return [i for i in imports if i.importer not in inside and i.imported not in inside]


def _visited(imports: list[Import], start: set[str], reached: set[str]) -> set[str]:
    """The modules the imports lead to from `start`, going no further than `reached`."""
    out: dict[str, set[str]] = defaultdict(set)
    for imp in imports:
        out[imp.importer].add(imp.imported)
    visited: set[str] = set()
    level = start
    while level := level - visited - reached:
        visited |= level
        level = {name for module in level for name in out[module]}
    return visited


def _shortest_first(chain: Chain) -> tuple[int, list[str], int]:
    return len(chain), [chain[0].importer, *(i.imported for i in chain)], chain[0].line


def _onward(imports: list[Import], reached: set[str]) -> dict[str, Import]:
    """Each module that leads to `reached`, with the first import of its shortest way
    there: breadth-first from `reached` back, the lowest name first among equals."""
    into: dict[str, list[Import]] = defaultdict(list)
    for imp in imports:
        into[imp.imported].append(imp)
    onward: dict[str, Import] = {}
    level = reached
    while level:
        nearer: dict[str, Import] = {}
        for module in sorted(level):
            for imp in into[module]:
                if imp.importer not in onward and imp.importer not in reached:
                    nearer.setdefault(imp.importer, imp)
        onward |= nearer
        level = set(nearer)
    return onward
