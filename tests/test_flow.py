"""The main direction of a tangle: which lines point up, which are main lines (A8, ADR 0040)."""

import random

import networkx as nx

import archview.model.flow as flow_module
from archview.model.cycles import digraph
from archview.model.flow import find_flow, lines_against
from archview.model.graph import Import


def named(*spec):
    """`a>b*3` is three imports from a to b; `b>a:typing` is a type-only import and
    `b>c:planned` one a plan added. `*n` may follow the pair or the kind."""
    lines: dict[tuple[str, str], list[Import]] = {}
    planned: set[Import] = set()
    for number, text in enumerate(spec, start=1):
        text, _, count = text.partition("*")
        pair, _, kind = text.partition(":")
        source, target = pair.split(">")
        for copy in range(int(count or 1)):
            imp = Import(
                importer=source,
                imported=target,
                file=f"{source}.py",
                line=number * 100 + copy,
                text=f"import {target}",
                type_checking=kind == "typing",
            )
            lines.setdefault((source, target), []).append(imp)
            if kind == "planned":
                planned.add(imp)
    nodes = sorted({name for pair in lines for name in pair})
    return nodes, lines, planned


def against(*spec):
    return set(find_flow(*named(*spec)).against)


def main(*spec):
    return set(find_flow(*named(*spec)).main)


def closure(nodes, edges):
    return set(nx.transitive_closure(digraph(nodes, edges)).edges)


def test_a_chain_has_nothing_against_it():
    assert against("a>b", "b>c") == set()
    assert main("a>b", "b>c") == {("a", "b"), ("b", "c")}


def test_a_line_a_longer_chain_makes_is_not_a_main_line():
    assert main("a>b", "b>c", "a>c*9") == {("a", "b"), ("b", "c")}


def test_of_two_boxes_the_thinner_line_goes_up():
    assert against("a>b", "b>a*3") == {("a", "b")}


def test_on_a_tie_the_pair_first_by_name_goes_up():
    assert against("discounts>shipping", "shipping>discounts") == {("discounts", "shipping")}


def test_imports_for_type_checking_go_up_before_imports_that_run():
    assert against("a>b", "b>a:typing*9") == {("b", "a")}


def test_a_line_with_both_kinds_counts_only_the_imports_that_run():
    assert against("a>b", "a>b:typing*5", "b>a*2") == {("a", "b")}


def test_a_planned_import_that_closes_a_loop_is_the_one_against():
    assert against("a>b", "b>a:planned*5") == {("b", "a")}
    assert against("a>b:typing", "b>a:planned") == {("b", "a")}


def test_the_fewest_imports_go_up_not_the_thinnest_line():
    assert against("a>b*3", "b>a*4", "b>c", "c>a*4") == {("a", "b")}


def test_only_the_tangle_is_touched():
    spec = ("top>a", "a>b*2", "b>a", "b>low", "top>low", "alone>low")

    assert against(*spec) == {("b", "a")}
    assert ("top", "low") not in main(*spec)


def test_a_box_that_imports_itself_is_neither_against_nor_main():
    assert against("a>a", "a>b") == set()
    assert main("a>a", "a>b") == {("a", "b")}


def test_a_view_without_a_loop_never_searches_for_lines_against(monkeypatch):
    def refuse(*args):
        raise AssertionError("searched a view with no loop")

    monkeypatch.setattr("archview.model.flow._against", refuse)
    nodes, lines, planned = named("a>b", "b>c:typing*2", "a>c:planned", "c>d*3")

    assert find_flow(nodes, lines, planned).against == frozenset()


def test_the_search_sees_only_the_tangle_and_its_own_lines(monkeypatch):
    seen = []
    original = flow_module._against

    def record(members, inside, planned):
        seen.append((members, set(inside)))
        return original(members, inside, planned)

    monkeypatch.setattr(flow_module, "_against", record)
    nodes, lines, planned = named("top>a", "a>b*2", "b>a", "b>low", "top>low", "alone>low")

    find_flow(nodes, lines, planned)

    assert seen == [(("a", "b"), {("a", "b"), ("b", "a")})]


def test_every_small_graph_keeps_the_promises():
    rng = random.Random(1)
    checked = 0
    while checked < 500:
        count = rng.randint(2, 9)
        names = [f"n{i}" for i in range(count)]
        spec = []
        for source in names:
            for target in names:
                if source != target and rng.random() < 0.35:
                    kind = rng.choice(["", ":typing", ":planned"])
                    spec.append(f"{source}>{target}{kind}*{rng.randint(1, 4)}")
        if not spec:
            continue
        checked += 1
        nodes, lines, planned = named(*spec)
        flow = find_flow(nodes, lines, planned)
        pairs = set(lines)
        down = digraph(nodes, pairs - flow.against)
        assert nx.is_directed_acyclic_graph(down)
        assert all(nx.has_path(down, t, s) for s, t in flow.against)
        row = {
            node: depth
            for depth, generation in enumerate(nx.topological_generations(down))
            for node in generation
        }
        assert all(row[t] < row[s] for s, t in flow.against)
        assert all(row[s] < row[t] for s, t in flow.main)
        assert closure(nodes, flow.main) == closure(nodes, down.edges)

        reversed_names = list(reversed(nodes))
        shuffled = {pair: list(reversed(imps)) for pair, imps in reversed(lines.items())}
        assert find_flow(reversed_names, shuffled, planned) == flow


def test_lines_against_is_the_same_set_as_the_flow():
    nodes, lines, planned = named("a>b*3", "b>a", "b>c", "c>a*4")

    assert lines_against(nodes, lines, planned) == find_flow(nodes, lines, planned).against
