"""Vertical ranks: importers on top, the most depended-upon at the bottom (A8)."""

from __future__ import annotations

from collections.abc import Iterable

import networkx as nx

from archview.model.cycles import digraph


def assign_layers(nodes: Iterable[str], edges: Iterable[tuple[str, str]]) -> dict[str, int]:
    """The row of each node: one below the lowest node that points at it. `edges` must
    have no loop, so leave out the ones that go against the flow (`find_flow`)."""
    generations = nx.topological_generations(digraph(nodes, edges))
    return {node: depth for depth, generation in enumerate(generations) for node in generation}
