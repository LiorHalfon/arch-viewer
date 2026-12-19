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


def import_key(imp: Import) -> tuple[str, int, str, str]:
    return (imp.file, imp.line, imp.importer, imp.imported)


def chains(
    imports: Iterable[Import], source: Callable[[str], bool], target: Callable[[str], bool]
) -> tuple[Chain, ...]:
    """The shortest chain from each import that leaves `source` and leads to `target`,
    given as tests of a module's name. Shortest first, then by name.

    A chain has two imports or more: an import straight into `target` is none. It never
    passes through either end, as that chain would only repeat a shorter one.
    """
    ordered = sorted(imports, key=import_key)
    modules = {name for i in ordered for name in (i.importer, i.imported)}
    inside = {m for m in modules if source(m)}
    reached = {m for m in modules if target(m)} - inside
    onward = _onward([i for i in ordered if not {i.importer, i.imported} & inside], reached)
    found = []
    for imp in ordered:
        if imp.importer in inside and imp.imported in onward:
            chain = [imp]
            while (step := onward.get(chain[-1].imported)) is not None:
                chain.append(step)
            found.append(tuple(chain))
    return tuple(sorted(found, key=_shortest_first))


def type_only(chain: Chain) -> bool:
    """Whether a step is an import only a type checker sees, so nothing follows the chain
    when the code runs."""
    return any(i.type_checking for i in chain)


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
