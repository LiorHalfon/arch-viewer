"""Aggregate a model into the view for one root (requirements A6-A10)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass, field
from itertools import chain

from archview.model.cycles import components, find_cycles
from archview.model.flow import Flow, find_flow
from archview.model.graph import Import, Kind, Model, Node, Pair, all_abstract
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
    """The import statements between this box and the others in the view, each way."""
    ca: int = 0
    ce: int = 0
    """The modules outside the box that import it, and the ones it imports, over the whole
    project: what `instability` is worked out from (ADR 0046)."""
    abstract: bool = False
    abstractness: float | None = None
    instability: float | None = None
    distance: float | None = None
    zone: str = "isolated"
    parent: str | None = None
    """The box this one is drawn inside, for a nested view. None for a top-level box."""


@dataclass(frozen=True, slots=True)
class ViewEdge:
    """All imports from one child of the root to another, counted.

    `abstract`: every import lands on a module that defines an abstraction, whatever else
    it defines (UML realisation arrow).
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

    def boxes(self) -> list[tuple[ViewNode, list[ViewNode]]]:
        """Each top-level box with the ones drawn inside it: the components a package of a
        workspace publishes (ADR 0013)."""
        inside: dict[str | None, list[ViewNode]] = defaultdict(list)
        for node in self.nodes:
            inside[node.parent].append(node)
        return [(node, inside[node.id]) for node in inside[None]]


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


def _outside(model: Model, root: str, keep: frozenset[str] | None) -> tuple[Import, ...]:
    """The imports `root` and what is below it make of third-party packages: of all of
    them, or only of those in `keep`."""
    found = index_of(model).outside.get(root, ())
    return found if keep is None else tuple(i for i in found if i.imported in keep)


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
    internal = frozenset(n.id for n in index_of(model).children.get(root, ()))
    if fold:
        internal = _folded(model, root, internal)
    outside = _outside(model, root, None if externals else keep)
    children = internal | {i.imported for i in outside}
    crossing = (*index_of(model).between.get(root, ()), *outside)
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
    children, grouped = _rolled_up(model, root, externals, keep, fold)
    outside = index_of(model).external
    component = components(children, grouped)
    flow = find_flow(children, grouped, planned)
    layer = assign_layers(children, grouped.keys() - flow.against)
    cycles = find_cycles(children, grouped)
    cyclic = frozenset(chain.from_iterable(cycles))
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
        for child in sorted(children, key=lambda c: (c in outside, c))
    )
    edges = tuple(
        _edge(model, pair, imports, component[pair[0]] == component[pair[1]], flow)
        for pair, imports in sorted(grouped.items())
    )
    return View(root=root, nodes=nodes, edges=edges, cycles=cycles)


def _edge(model: Model, pair: Pair, imports: list[Import], in_cycle: bool, flow: Flow) -> ViewEdge:
    return ViewEdge(
        source=pair[0],
        target=pair[1],
        count=len(imports),
        in_cycle=in_cycle,
        imports=tuple(imports),
        abstract=all(_offers_abstraction(model, i.imported) for i in imports),
        type_checking=all(i.type_checking for i in imports),
        against=pair in flow.against,
        main=pair in flow.main,
    )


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


def _offers_abstraction(model: Model, module: str) -> bool:
    node = index_of(model).nodes.get(module)
    return node is not None and node.abstractions > 0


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
    node = index_of(model).nodes[node_id]
    if node.kind == "external":
        return ViewNode(
            node.id, node.id, "external", 0, layer, in_cycle, len(incoming), 0, zone="external"
        )
    files = _files(model, node_id, root)
    abstractions = sum(n.abstractions for n in files)
    definitions = sum(n.definitions for n in files)
    ca, ce = _coupling(model, node_id, root)
    m = metrics(
        ca=ca,
        ce=ce,
        abstractions=abstractions,
        definitions=definitions,
        threshold=threshold,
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
        ca=ca,
        ce=ce,
        abstract=all_abstract(abstractions, definitions),
        abstractness=m.abstractness,
        instability=m.instability,
        distance=m.distance,
        zone=m.zone,
    )


def _coupling(model: Model, node_id: str, root: str) -> tuple[int, int]:
    """How many of the project's modules outside a box import something in it, and how many
    it imports. Third-party packages do not count."""
    index = index_of(model)
    inside = _inside(model, node_id, root)
    importers = {i.importer for name in inside for i in index.reaching.get(name, ())}
    imported = {i.imported for name in inside for i in index.made_by.get(name, ())}
    reached = {name for name in imported - index.external if name in index.nodes}
    return len(importers - inside), len(reached - inside)


def _inside(model: Model, node_id: str, root: str) -> frozenset[str]:
    """The names a box stands for: everything at or below it, or for a folded root, the
    root itself and its own modules."""
    if node_id == root:
        return own_modules(model, root) | {root}
    return frozenset(index_of(model).names[node_id])


def _files(model: Model, node_id: str, root: str) -> tuple[Node, ...]:
    """The nodes with a file that a box stands for."""
    inside = _inside(model, node_id, root)
    return tuple(n for n in index_of(model).files.get(node_id, ()) if n.id in inside)


def tangled_packages(model: Model) -> frozenset[str]:
    """Packages that have a cycle among their children, or anywhere further down (V6)."""
    with_cycles = [
        n.id for n in model.nodes if n.kind == "package" and find_cycles(*_rolled_up(model, n.id))
    ]
    tangled: set[str] = set()
    for package in with_cycles:
        tangled.update(ancestors(package, model.separator))
    return frozenset(tangled)
