"""Render a view as a Mermaid flowchart, for markdown in PRs and docs (requirement V12)."""

from __future__ import annotations

import re
from collections.abc import Callable, Collection

from archview.model.graph import Pair
from archview.model.view import View, ViewEdge, ViewNode

CLASSES = [
    "  classDef cycle stroke:#d62828,color:#d62828,stroke-width:2px",
    "  classDef abstract fill:#dcefd9",
    "  classDef external stroke-dasharray:4 3",
]
CLASS_MEMBERS: dict[str, Callable[[ViewNode], bool]] = {
    "cycle": lambda n: n.in_cycle,
    "abstract": lambda n: n.abstract,
    "external": lambda n: n.kind == "external",
}


def _id(node_id: str) -> str:
    return "n_" + re.sub(r"\W", "_", node_id)


def _node(node: ViewNode, indent: str = "  ") -> str:
    modules = "1 module" if node.module_count == 1 else f"{node.module_count} modules"
    nested = node.parent is not None
    label = node.name if node.kind != "package" or nested else f"{node.name}<br/>{modules}"
    shape = f'(["{label}"])' if node.kind == "external" else f'["{label}"]'
    return f"{indent}{_id(node.id)}{shape}"


def _nodes(view: View) -> list[str]:
    """Node lines, nesting a package's published components inside a subgraph."""
    lines = []
    for node, inside in view.boxes():
        if not inside:
            lines.append(_node(node))
            continue
        lines += [
            f'  subgraph sg_{_id(node.id)}[" "]',
            _node(node, "    "),
            *(_node(c, "    ") for c in inside),
            "  end",
        ]
    return lines


def _arrow(edge: ViewEdge, violating: bool) -> str:
    if violating:
        return f"-. {edge.count} ✗ .->"
    if edge.type_checking:
        return f"-. {edge.count} .->"
    return f"-- {edge.count} -->"


def to_mermaid(view: View, violations: Collection[Pair] = ()) -> str:
    lines = [
        f"%% archview: {view.root}",
        "flowchart TB",
        *_nodes(view),
        *(
            f"  {_id(e.source)} {_arrow(e, (e.source, e.target) in violations)} {_id(e.target)}"
            for e in view.edges
        ),
        *CLASSES,
        *_class_lines(view),
        *_cycle_lines(view),
    ]
    return "\n".join(lines) + "\n"


def _class_lines(view: View) -> list[str]:
    """Which boxes each of `CLASSES` styles."""
    styled = {
        name: [_id(n.id) for n in view.nodes if has(n)] for name, has in CLASS_MEMBERS.items()
    }
    return [f"  class {','.join(ids)} {name}" for name, ids in styled.items() if ids]


def _cycle_lines(view: View) -> list[str]:
    """The style of the arrows in a cycle, which Mermaid names by their place in the list."""
    cyclic = [str(i) for i, e in enumerate(view.edges) if e.in_cycle]
    return [f"  linkStyle {','.join(cyclic)} stroke:#d62828,stroke-width:2px"] if cyclic else []
