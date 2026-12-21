"""The main direction of a view: which lines point up inside a tangle, and which lines
carry the rest of the picture (requirement A8, ADR 0040).

A tangle is a group of boxes that import each other in circles. Inside it, the lines
that point up are the ones to draw in red. Every other line that is not already
implied by a longer chain of lines is a main line.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass

import networkx as nx

from archview.model.cycles import digraph, find_cycles
from archview.model.graph import Import, Pair

Lines = Mapping[Pair, Sequence[Import]]
Ties = dict[str, dict[str, int]]


@dataclass(frozen=True, slots=True)
class Flow:
    """`against` points up inside a tangle; `main` points down and is not implied."""

    against: frozenset[Pair]
    main: frozenset[Pair]


def find_flow(nodes: Iterable[str], lines: Lines, planned: Collection[Import] = ()) -> Flow:
    """The lines that point up, and the main lines that are left once the implied ones
    are taken out."""
    nodes = tuple(nodes)
    against = lines_against(nodes, lines, planned)
    rest = digraph(nodes, [pair for pair in lines if pair not in against and pair[0] != pair[1]])
    return Flow(against=against, main=frozenset(nx.transitive_reduction(rest).edges))


def lines_against(
    nodes: Iterable[str], lines: Lines, planned: Collection[Import] = ()
) -> frozenset[Pair]:
    """The lines that point up. Same as `find_flow(...).against`, without the main lines.
    Only the tangles are searched, so a view without a loop pays nothing."""
    against: set[Pair] = set()
    for group in find_cycles(nodes, lines.keys()):
        members = set(group)
        inside = {
            pair: imports
            for pair, imports in lines.items()
            if pair[0] in members and pair[1] in members
        }
        against |= _against(group, inside, planned)
    return frozenset(against)


def _by_strength(
    lines: Lines, planned: Collection[Import]
) -> tuple[dict[Pair, int], dict[Pair, int], dict[Pair, int]]:
    """Each line goes under its strongest kind: 0 imports that run, 1 type checking only,
    2 planned. The count is the number of imports of that kind."""
    runs: dict[Pair, int] = {}
    typing: dict[Pair, int] = {}
    later: dict[Pair, int] = {}
    stages = (runs, typing, later)
    for pair, imports in lines.items():
        if pair[0] == pair[1]:
            continue
        kinds = [2 if imp in planned else 1 if imp.type_checking else 0 for imp in imports]
        strongest = min(kinds)
        stages[strongest][pair] = kinds.count(strongest)
    return runs, typing, later


def _against(members: tuple[str, ...], lines: Lines, planned: Collection[Import]) -> set[Pair]:
    """In stages, and no stage changes what a stronger one settled: the imports that run
    decide the order, then type-only and planned ones go up only if they close a loop."""
    runs, typing, later = _by_strength(lines, planned)
    up = _uphill(members, runs)
    down = digraph(members, runs.keys() - up.keys())
    against: set[Pair] = set()
    for stage in (up, typing, later):
        # Thickest first; on a tie the pair first by name comes last, so it is the one to go up.
        for source, target in sorted(sorted(stage, reverse=True), key=lambda p: -stage[p]):
            if nx.has_path(down, target, source):
                against.add((source, target))
            else:
                down.add_edge(source, target)
    return against


def _uphill(members: tuple[str, ...], runs: Mapping[Pair, int]) -> dict[Pair, int]:
    """The lines that go up once each tangle's boxes are in order."""
    up: dict[Pair, int] = {}
    for tangle in find_cycles(members, runs):
        place = {name: i for i, name in enumerate(_order(tangle, runs))}
        up |= {
            p: n for p, n in runs.items() if set(p) <= place.keys() and place[p[0]] > place[p[1]]
        }
    return up


def _order(members: tuple[str, ...], weights: Mapping[Pair, int]) -> list[str]:
    """Boxes nothing here needs go to the bottom, boxes nothing here uses to the top, and
    when neither is left, the one that imports most more than it is imported."""
    out, into = _ties(members, weights)
    rest = sorted(members, reverse=True)
    top: list[str] = []
    bottom: list[str] = []
    while rest:
        leaving, coming = _counted(rest, out), _counted(rest, into)
        needs_nothing = next((m for m in rest if not leaving[m]), None)
        pick = needs_nothing or _next_on_top(rest, leaving, coming)
        (bottom if needs_nothing else top).append(pick)
        rest.remove(pick)
    return _improved([*top, *reversed(bottom)], out, into)


def _ties(members: tuple[str, ...], weights: Mapping[Pair, int]) -> tuple[Ties, Ties]:
    """How many imports each member makes of each other one, and how many it gets."""
    out: Ties = {m: {} for m in members}
    into: Ties = {m: {} for m in members}
    for (a, b), n in weights.items():
        if a in out and b in out:
            out[a][b] = into[b][a] = n
    return out, into


def _counted(rest: list[str], ties: Ties) -> dict[str, int]:
    """The imports between each box in `rest` and the others in it."""
    left = set(rest)
    return {m: sum(n for other, n in ties[m].items() if other in left) for m in rest}


def _next_on_top(rest: list[str], leaving: dict[str, int], coming: dict[str, int]) -> str:
    unused = next((m for m in rest if not coming[m]), None)
    return unused or max(rest, key=lambda m: leaving[m] - coming[m])


def _improved(order: list[str], out: Ties, into: Ties) -> list[str]:
    """Move one box at a time to where the fewest imports go up, until no move helps."""
    moved = True
    while moved:
        moved = False
        for name in list(order):
            at = order.index(name)
            best, to, gain = 0, at, 0
            for k in range(at - 1, -1, -1):
                gain += out[name].get(order[k], 0) - into[name].get(order[k], 0)
                if gain > best:
                    best, to = gain, k
            gain = 0
            for k in range(at + 1, len(order)):
                gain += into[name].get(order[k], 0) - out[name].get(order[k], 0)
                if gain > best:
                    best, to = gain, k
            if best:
                order.insert(to, order.pop(at))
                moved = True
    return order
