"""Aggregate a model into the view for one root (requirements A6-A10)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass, field

from archview.model.cycles import components, find_cycles
from archview.model.flow import Pair, find_flow
from archview.model.graph import Import, Kind, Model
from archview.model.index import index_of, own_modules
from archview.model.layers import assign_layers
from archview.model.metrics import DEFAULT_THRESHOLD, metrics
from archview.model.names import ancestors, last


@dataclass(frozen=True, slots=True)
class ViewNode:
    """One box in the diagram: a direct child of the root, or an external package."""

    id: str
    name: str
    kind: Kind
    module_count: int
    layer: int
    in_cycle: bool
    fan_in: int
    fan_out: int
    abstract: bool = False
    abstractness: float = 0.0
    instability: float | None = None
    distance: float | None = None
    zone: str = "isolated"
    parent: str | None = None
    """The box this one is drawn inside, for a nested view. None for a top-level box."""


@dataclass(frozen=True, slots=True)
class ViewEdge:
    """All imports from one child of the root to another, counted.

    `abstract`: every import lands on an abstract module (UML realisation arrow).
    `type_checking`: every import is for type checkers only.
    `against`: it points up inside a tangle. `main`: it points down, and it is the only way
    down from its source to its target: no lines through other boxes lead there too.
    """

    source: str
    target: str
    count: int
    in_cycle: bool
    imports: tuple[Import, ...] = field(default_factory=tuple)
    abstract: bool = False
    type_checking: bool = False
    against: bool = False
    main: bool = False


@dataclass(frozen=True, slots=True)
class View:
    root: str
    nodes: tuple[ViewNode, ...]
    edges: tuple[ViewEdge, ...]
    cycles: tuple[tuple[str, ...], ...]


def _owner(module: str, children: frozenset[str], sep: str) -> str | None:
    """The child of the root that `module` belongs to, if any: its nearest ancestor among
    `children`, since a folded root is a child that every other child lies below."""
    return next((c for c in reversed(ancestors(module, sep)) if c in children), None)


def _folded(model: Model, root: str, internal: frozenset[str]) -> frozenset[str]:
    """`internal` with the root's own modules counted as one child: the root itself,
    standing for them and its own file. It is left out when there is nothing to stand
    for - no own module, and a root file that no import in the subtree touches."""
    own = own_modules(model, root)
    touched = any(root in (i.importer, i.imported) for i in index_of(model).between.get(root, ()))
    kept = internal - own
    return kept | {root} if own or touched else kept


def _grouped_imports(
    imports: Iterable[Import], children: frozenset[str], sep: str
) -> dict[Pair, list[Import]]:
    """The imports rolled up to the pair of children each one connects."""
    grouped: dict[Pair, list[Import]] = defaultdict(list)
    for imp in imports:
        source = _owner(imp.importer, children, sep)
        target = _owner(imp.imported, children, sep)
        if source is not None and target is not None and source != target:
            grouped[(source, target)].append(imp)
    return grouped


def _rolled_up(
    model: Model,
    root: str,
    externals: bool = False,
    keep: frozenset[str] = frozenset(),
    fold: bool = False,
) -> tuple[frozenset[str], dict[Pair, list[Import]]]:
    """The children of `root`, and the imports between them by the pair they connect. The
    options are `build_view`'s."""
    index = index_of(model)
    internal = frozenset(n.id for n in index.children.get(root, ()))
    if fold:
        internal = _folded(model, root, internal)
    outside = index.outside.get(root, ())
    found = frozenset(i.imported for i in outside)
    shown = found if externals else (found & keep)
    children = internal | shown
    crossing = (*index.between.get(root, ()), *(i for i in outside if i.imported in shown))
    return children, _grouped_imports(crossing, children, model.separator)


def build_view(
    model: Model,
    root: str,
    externals: bool = False,
    threshold: float = DEFAULT_THRESHOLD,
    keep: frozenset[str] = frozenset(),
    fold: bool = False,
    planned: Collection[Import] = (),
) -> View:
    """The children of `root` and the counted edges between them; with `externals`,
    the third-party packages the subtree imports become boxes too, and `keep` names
    outside packages to show even without `externals` (a rule broken by reaching one).
    With `fold`, the root's own modules are one child, the root itself (issue #25).
    `planned` are the imports a plan added: they go against the flow before the code's."""
    index = index_of(model)
    children, grouped = _rolled_up(model, root, externals, keep, fold)
    component = components(children, grouped)
    cycles = find_cycles(children, grouped)
    cyclic = {name for cycle in cycles for name in cycle}
    flow = find_flow(children, grouped, planned)
    layer = assign_layers(children, grouped.keys() - flow.against)
    incoming, outgoing = _ends(grouped)

    nodes = tuple(
        _node(
            model,
            child,
            root,
            incoming.get(child, ()),
            outgoing.get(child, ()),
            layer[child],
            child in cyclic,
            threshold,
        )
        for child in sorted(children, key=lambda c: (index.nodes[c].kind == "external", c))
    )
    edges = tuple(
        ViewEdge(
            source=s,
            target=t,
            count=len(imports),
            in_cycle=component[s] == component[t],
            imports=tuple(imports),
            abstract=all(_is_abstract(model, i.imported) for i in imports),
            type_checking=all(i.type_checking for i in imports),
            against=(s, t) in flow.against,
            main=(s, t) in flow.main,
        )
        for (s, t), imports in sorted(grouped.items())
    )
    return View(root=root, nodes=nodes, edges=edges, cycles=cycles)


def _ends(
    grouped: dict[Pair, list[Import]],
) -> tuple[dict[str, list[Import]], dict[str, list[Import]]]:
    """The imports that arrive at each child, and the ones that leave it."""
    incoming: dict[str, list[Import]] = defaultdict(list)
    outgoing: dict[str, list[Import]] = defaultdict(list)
    for (source, target), imports in grouped.items():
        outgoing[source] += imports
        incoming[target] += imports
    return incoming, outgoing


def _is_abstract(model: Model, module: str) -> bool:
    node = index_of(model).nodes.get(module)
    return node is not None and node.abstract


def _node(
    model: Model,
    node_id: str,
    root: str,
    incoming: Sequence[Import],
    outgoing: Sequence[Import],
    layer: int,
    in_cycle: bool,
    threshold: float,
) -> ViewNode:
    index = index_of(model)
    node = index.nodes[node_id]
    files = index.files.get(node_id, ())
    if node_id == root:  # folded: the root's own file and its own modules
        own = own_modules(model, root) | {root}
        files = tuple(n for n in files if n.id in own)
    coded = [n for n in files if not n.bare]
    abstract = sum(1 for n in coded if n.abstract)
    internal_out = [
        i
        for i in outgoing
        if i.imported in index.nodes and index.nodes[i.imported].kind != "external"
    ]
    m = metrics(
        ca=len({i.importer for i in incoming}),
        ce=len({i.imported for i in internal_out}),
        abstract=abstract,
        modules=len(coded),
        threshold=threshold,
    )
    if node.kind == "external":
        return ViewNode(
            node.id, node.id, "external", 0, layer, in_cycle, len(incoming), 0, zone="external"
        )
    name = last(root, model.separator) if node_id == root else node.id[len(root) + 1 :]
    return ViewNode(
        id=node.id,
        name=name,
        kind=node.kind,
        module_count=len(files),
        layer=layer,
        in_cycle=in_cycle,
        fan_in=len(incoming),
        fan_out=len(outgoing),
        abstract=bool(coded) and abstract == len(coded),
        abstractness=m.abstractness,
        instability=m.instability,
        distance=m.distance,
        zone=m.zone,
    )


def tangled_packages(model: Model) -> frozenset[str]:
    """Packages that have a cycle among their children, or anywhere further down (V6)."""
    with_cycles = [
        n.id for n in model.nodes if n.kind == "package" and find_cycles(*_rolled_up(model, n.id))
    ]
    tangled: set[str] = set()
    for package in with_cycles:
        tangled.update(ancestors(package, model.separator))
    return frozenset(tangled)
