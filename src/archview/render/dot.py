"""Render a view as Graphviz DOT: layered boxes, counted edges, red lines against the flow.

Colours are set in the DOT so `archview graph --dot | dot -Tsvg` looks right on its
own; `class` attributes let the web UI restyle the same SVG for its themes.

Legend (V6-V8): packages are UML components, modules plain boxes, abstract nodes
green, external packages dashed. Edges to abstractions end in a hollow triangle,
edges only for type checkers are dotted, edges that go up inside a tangle red (ADR
0038), rule violations orange and dashed. A plan's components and lines (ADR 0025)
are purple and dashed; the lines it removes are faded and take no part in the layout.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Collection

from archview.model.view import View, ViewEdge, ViewNode

STYLES = [
    '  node [shape=box style="rounded,filled" fontname="Helvetica"'
    ' fillcolor="#e2ecf7" color="#7890a0"];',
    '  edge [color="#556677" fontname="Helvetica" fontsize=9];',
]
ABSTRACT_FILL = "#dcefd9"
PLANNED = "#7048e8"
REMOVING = "#b0b8c0"
Pair = tuple[str, str]


def _header(ranksep: str) -> list[str]:
    return [
        f"  rankdir=TB; newrank=true; splines=true; nodesep=0.5; ranksep={ranksep};",
        *STYLES,
    ]


def _label(node: ViewNode, tangled: bool) -> str:
    mark = " ⟲" if tangled else ""
    if node.kind in ("module", "external") or node.parent is not None:
        return node.name
    modules = "1 module" if node.module_count == 1 else f"{node.module_count} modules"
    return f"{node.name}{mark}\\n({modules})"


def _classes(node: ViewNode, tangled: bool) -> str:
    names: list[str] = [node.kind]
    if node.in_cycle:
        names.append("cycle")
    if tangled:
        names.append("tangled")
    if node.abstract:
        names.append("abstract")
    if node.zone in ("pain", "useless"):
        names.append(f"zone-{node.zone}")
    return " ".join(names)


def _shape(node: ViewNode) -> str:
    if node.kind == "package":
        return ' shape=component style="filled"'
    if node.kind == "external":
        return ' style="rounded,dashed" fillcolor="#ffffff"'
    return ' fillcolor="#f7f7f7" penwidth=2'


def _node_line(node: ViewNode, tangled: bool, planned: bool = False) -> str:
    red = ' fontcolor="red"' if node.in_cycle or tangled else ""
    green = f' fillcolor="{ABSTRACT_FILL}"' if node.abstract else ""
    classes = _classes(node, tangled)
    purple = ""
    if planned:
        purple = f' color="{PLANNED}" fontcolor="{PLANNED}" style="rounded,dashed"'
        classes += " planned"
    return (
        f'  "{node.id}" [label="{_label(node, tangled)}"{red}{_shape(node)}{green}{purple}'
        f' class="{classes}"];'
    )


def _edge_line(
    edge: ViewEdge, violating: bool, planned: bool = False, removing: bool = False
) -> str:
    attrs, classes = [], []
    if removing:  # faded, and left out of the layout: the line is going away
        attrs.append(f'color="{REMOVING}" style="dashed" constraint=false')
        classes.append("removing")
    else:
        if edge.against:  # the one kind of line drawn red; the rest of a tangle stays plain
            attrs.append('color="red" penwidth=2 constraint=false')
        if edge.in_cycle:
            classes.append("cycle")
        if edge.against:
            classes.append("against")
        if violating:
            attrs.append('color="#d9480f" style="dashed" penwidth=2')
            classes.append("violation")
        elif edge.type_checking:
            attrs.append('style="dotted"')
            classes.append("typing")
        if planned:  # a broken rule or a line against the flow keeps its own colour
            if not (violating or edge.against):
                attrs.append(f'color="{PLANNED}" style="dashed"')
            classes.append("planned")
    if edge.abstract:
        attrs.append("arrowhead=onormal")
        classes.append("abstract")
    extra = "".join(f" {a}" for a in attrs)
    cls = f' class="{" ".join(classes)}"' if classes else ""
    return f'  "{edge.source}" -> "{edge.target}" [label="{edge.count}"{extra}{cls}];'


def _components(view: View) -> dict[str, list[ViewNode]]:
    """The published components of each package that has some, by the package's id."""
    inside: dict[str, list[ViewNode]] = defaultdict(list)
    for node in view.nodes:
        if node.parent is not None:
            inside[node.parent].append(node)
    return inside


def _node_lines(view: View, tangled: Collection[str], planned: Collection[str] = ()) -> list[str]:
    """Node lines, with a package that publishes components drawn as a cluster.

    The package node and its published components sit inside one box, so an edge to a
    component lands on that component and an edge to the package lands on the package
    itself - visibly going past the published surface rather than through it.
    """
    components = _components(view)
    lines = []
    for node in view.nodes:
        if node.parent is not None:
            continue
        inside = components.get(node.id)
        if not inside:
            lines.append(_node_line(node, node.id in tangled, node.id in planned))
            continue
        lines.append(f'  subgraph "cluster_{node.id}" {{')
        lines.append('    style="rounded"; color="#7890a0"; labelloc=b; label="";')
        lines.append("  " + _node_line(node, node.id in tangled, node.id in planned).lstrip())
        lines.extend("  " + _node_line(c, False, c.id in planned).lstrip() for c in inside)
        lines.append("  }")
    return lines


def to_dot(
    view: View,
    tangled: Collection[str] = (),
    violations: Collection[Pair] = (),
    planned: Collection[str] = (),
    planned_edges: Collection[Pair] = (),
    removing: Collection[Pair] = (),
) -> str:
    """`tangled`: packages with a cycle somewhere inside; `violations`: edges that break
    rules; `planned`, `planned_edges` and `removing`: what a plan adds and takes out."""
    lines = [f'digraph "{view.root}" {{', *_header("0.9")]
    lines.extend(_rows(view))
    lines.extend(_node_lines(view, tangled, planned))
    lines.extend(
        _edge_line(
            e,
            (e.source, e.target) in violations,
            (e.source, e.target) in planned_edges,
            (e.source, e.target) in removing,
        )
        for e in view.edges
    )
    lines.append("}")
    return "\n".join(lines) + "\n"


def _rows(view: View) -> list[str]:
    """One `rank=same` line per row: its packages, each followed by its components. A line
    that goes up holds nothing in place, so the row has to hold a component itself."""
    components = _components(view)
    by_layer: dict[int, list[ViewNode]] = defaultdict(list)
    for node in view.nodes:
        if node.parent is None:
            by_layer[node.layer].append(node)
    lines = []
    for layer in sorted(by_layer):
        members = [m for n in by_layer[layer] for m in (n, *components.get(n.id, ()))]
        ids = " ".join(f'"{m.id}"' for m in members)
        lines.append(f"  {{ rank=same; {ids} }}")
    return lines


def to_layout_dot(view: View, tangled: Collection[str] = (), planned: Collection[str] = ()) -> str:
    """What the page lays out: boxes, rows and main lines, with no counts or line marks.

    The lines that go up and the implied ones are left out, so the order comes from the
    flow alone. A package's published components are held in its row.
    """
    lines = [f'digraph "{view.root}" {{', *_header("0.5")]
    lines.extend(_rows(view))
    lines.extend(_node_lines(view, tangled, planned))
    lines.extend(f'  "{e.source}" -> "{e.target}";' for e in view.edges if e.main)
    lines.append("}")
    return "\n".join(lines) + "\n"
