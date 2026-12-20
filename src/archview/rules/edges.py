"""The imports as the rules see them: grouped by the components they connect, less the ones
an exception exempts, and which components there are to group by (requirement C3).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, replace

from archview.model.graph import Import, Model, Node
from archview.model.index import index_of, own_modules
from archview.model.names import within
from archview.model.patterns import below, matches_name
from archview.rules.components import ComponentMap
from archview.rules.config import EXCEPTION_KINDS, Config, Exemption
from archview.rules.report import Pair, and_join


def component_map(config: Config, model: Model, fold: bool = False) -> ComponentMap:
    """The components `config` defines on `model`. With `fold`, the modules directly in
    the project join its own root module's component (`cycles --fold-root-modules`)."""
    return ComponentMap(
        model.project,
        model.separator,
        config.components,
        frozenset(config.ignored),
        _extra_roots(model),
        base=config.scope,
        folded=own_modules(model, model.project) if fold else frozenset(),
    )


def _extra_roots(model: Model) -> frozenset[str]:
    """The extra top-level packages `build_model` graphed alongside the project
    (issue #10): an internal node with no parent that is not the project itself -
    exactly as `Node.parent` is `None` for the project's own root (ADR 0006)."""
    return frozenset(
        n.id
        for n in model.nodes
        if n.parent is None and n.kind != "external" and n.id != model.project
    )


@dataclass(frozen=True, slots=True)
class Edges:
    """Imports grouped by the pair they connect, split by whether the target is inside."""

    internal: dict[Pair, list[Import]]
    outside: dict[Pair, list[Import]]
    exceptions_used: set[int]


def component_edges(model: Model, components: ComponentMap, config: Config | None = None) -> Edges:
    """Imports grouped by the components they connect, minus exempted ones.

    `outside` holds the imports whose target is an external node; `exceptions_used`
    holds the indexes of the exceptions that exempted something, so unused ones
    can be reported.
    """
    exemptions = config.exceptions if config else ()
    external = index_of(model).external
    internal: dict[Pair, list[Import]] = defaultdict(list)
    outside: dict[Pair, list[Import]] = defaultdict(list)
    used: set[int] = set()
    for imp in model.imports:
        pair = _pair(imp, components, external)
        if pair is None:
            continue
        hit = exemption(imp, exemptions, model.separator)
        if hit is not None:
            used.add(hit)
            continue
        bucket = outside if imp.imported in external else internal
        bucket[pair].append(imp)
    return Edges(dict(sorted(internal.items())), dict(sorted(outside.items())), used)


def _pair(imp: Import, components: ComponentMap, external: frozenset[str]) -> Pair | None:
    """(source component, target) for an import the rules care about, else None."""
    source = components.of(imp.importer)
    if source is None:
        return None
    if imp.imported in external:
        target = components.outside(imp.imported)
        return None if target is None else (source, target)
    target = components.of(imp.imported)
    return None if target is None or target == source else (source, target)


def in_full(
    exceptions: tuple[Exemption, ...], whole: Model, scope: str | None
) -> tuple[Exemption, ...]:
    """A nested rules file's exceptions, each pattern read below its `scope` (issue #22),
    or in full when it matches no module there: an import may be of a package outside the
    project, and a step of a chain may lie anywhere in the project (ADR 0035)."""
    if scope is None:
        return exceptions
    sep = whole.separator
    nodes = [n.id for n in whole.nodes]

    def full(pattern: str) -> str:
        inside = below(pattern, scope, sep)
        return inside if any(matches_name(inside, n, sep) for n in nodes) else pattern

    return tuple(
        replace(e, importer=full(e.importer), imported=full(e.imported)) for e in exceptions
    )


def exemption(imp: Import, exemptions, sep: str) -> int | None:
    """The index of the first exception that exempts `imp`."""
    for index, e in enumerate(exemptions):
        if (
            matches_name(e.importer, imp.importer, sep)
            and matches_name(e.imported, imp.imported, sep)
            and (e.kind is None or EXCEPTION_KINDS[e.kind](imp))
        ):
            return index
    return None


@dataclass(frozen=True, slots=True)
class Leftover:
    """A component left with nothing but the `__init__` of `packages` once the modules
    below them went to other components, `taken_by` (issue #23)."""

    packages: tuple[str, ...]
    taken_by: tuple[str, ...]

    def __str__(self) -> str:
        return f"only the __init__ of {and_join(self.packages)}"


def leftovers(model: Model, components: ComponentMap) -> dict[str, Leftover]:
    """The components that own only package roots, with other components owning modules
    below them: what is left of a package split into components."""
    owned = _owned(model, components)
    found = {}
    for component, nodes in sorted(owned.items()):
        if all(n.kind == "package" for n in nodes):
            packages = tuple(n.id for n in nodes)
            others = {other: ns for other, ns in owned.items() if other != component}
            if taken := _below_any(packages, others, model.separator):
                found[component] = Leftover(packages, taken)
    return found


def _owned(model: Model, components: ComponentMap) -> dict[str, list[Node]]:
    """Each component's nodes that have a file, but for the project's own root module."""
    owned: dict[str, list[Node]] = defaultdict(list)
    for node in model.nodes:
        if node.file and node.id != model.project:
            component = components.of(node.id)
            if component is not None:
                owned[component].append(node)
    return owned


def _below_any(
    packages: tuple[str, ...], owned: dict[str, list[Node]], sep: str
) -> tuple[str, ...]:
    """The components that own a node in one of `packages`."""
    return tuple(
        component
        for component, nodes in sorted(owned.items())
        if any(within(n.id, p, sep) for n in nodes for p in packages)
    )


def present_components(model: Model, components: ComponentMap) -> tuple[str, ...]:
    """Components that own at least one file. The project's own root module, and what
    is left of a package split into components (`leftovers`), count only if they import
    or are imported."""
    found = {components.of(n.id) for n in model.nodes if n.file and n.id != model.project}
    touched = {components.of(i.importer) for i in model.imports} | {
        components.of(i.imported) for i in model.imports
    }
    found -= set(leftovers(model, components)) - touched
    if components.of(model.project) in touched:
        found.add(components.of(model.project))
    found.discard(None)
    return tuple(sorted(found))  # type: ignore[arg-type]


def checked_imports(model: Model, config: Config) -> Model:
    """The model as the rules see it: TYPE_CHECKING imports dropped unless included (A4)."""
    if config.type_checking_imports == "include":
        return model
    return replace(model, imports=tuple(i for i in model.imports if not i.type_checking))
