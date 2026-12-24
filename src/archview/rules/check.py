"""Check one project, or one nested scope, against its rules (requirements C3, C4, G4).

The checker reports; it never fixes. `refused.py` turns away rules that could never fire,
`edges.py` groups the imports by component, `problems.py` and `indirect.py` hold them
against the rules, `notices.py` says what was not checked or does nothing, and `report.py`
is what comes out. The metrics and their zones are worked out here.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Collection
from dataclasses import replace

from archview.model.graph import Import, Model, Pair
from archview.model.index import index_of
from archview.model.metrics import Metrics, metrics
from archview.rules.components import ComponentMap
from archview.rules.config import Config, grants
from archview.rules.edges import (
    checked_imports,
    component_edges,
    component_map,
    in_full,
    leftovers,
    present_components,
)
from archview.rules.indirect import chain_problems, ends_of_chains
from archview.rules.notices import Checked, notices
from archview.rules.problems import by_name, cycle_problems, rule_problems
from archview.rules.qualified import Names, admitted, names_of, owner
from archview.rules.refused import refuse_names, refuse_parts
from archview.rules.report import Problem, Report
from archview.rules.why import explained


def check(
    model: Model,
    config: Config,
    in_workspace: bool = False,
    whole: Model | None = None,
    planned: Collection[Import] = (),
) -> Report:
    """`model` against `config`. A nested scope passes the `whole` project too, since a
    chain between its children may run through the rest of it (ADR 0035) and the metrics
    count what leans on them from there (ADR 0046). `planned` are
    the imports a plan added: a cycle's hint prefers to name one that closes the loop."""
    whole = checked_imports(whole or model, config)
    model = checked_imports(model, config)
    components = component_map(config, model)
    present = present_components(model, components)
    left = leftovers(model, components)
    refuse_names(whole, model, config, components)
    names = names_of(config, model, components, present)
    refuse_parts(whole, config, names)
    read = replace(config, exceptions=in_full(config.exceptions, whole, config.scope))
    edges = component_edges(model, components, read)
    measured = component_metrics(
        model, components, edges.internal, present, config.metrics.threshold, whole
    )
    chained = ends_of_chains(whole, config, components)

    problems = explained(
        [
            *by_name(
                [
                    *rule_problems(edges, present, config, names, left),
                    *chain_problems(whole, read, components, names, edges.exceptions_used),
                ]
            ),
            *cycle_problems(edges.internal, present, config, planned),
            *_zone_problems(measured, config),
        ],
        config.change_reason,
        whole={*present, *chained, *index_of(model).external},
    )
    seen = Checked(
        model, whole, config, components, present, names, edges, left, chained, in_workspace
    )
    return Report(
        model.project,
        present,
        tuple(problems),
        notices(seen),
        measured,
        _unused(edges.internal, present, config, names),
    )


def component_metrics(
    model: Model,
    components: ComponentMap,
    edges: dict[Pair, list[Import]],
    present: tuple[str, ...],
    threshold: float,
    whole: Model,
) -> dict[str, Metrics]:
    """Each component's numbers over the `whole` project: from the `edges` between the
    components, and from what a nested scope's children share with the rest of it."""
    counts = _definition_counts(model, components)
    importers: dict[str | None, set[str]] = defaultdict(set)
    imported: dict[str | None, set[str]] = defaultdict(set)
    for (source, target), imports in edges.items():
        importers[target].update(i.importer for i in imports)
        imported[source].update(i.imported for i in imports)
    inwards, outwards = _crossing(model, whole)
    for i in inwards:
        importers[components.of(i.imported)].add(i.importer)
    for i in outwards:
        imported[components.of(i.importer)].add(i.imported)
    return {c: metrics(len(importers[c]), len(imported[c]), *counts[c], threshold) for c in present}


def _crossing(model: Model, whole: Model) -> tuple[list[Import], list[Import]]:
    """The imports the rest of the project makes of a nested scope's `model`, and the ones
    the scope makes of the rest. There are none when `model` is the whole project."""
    index = index_of(whole)
    own = index.nodes.keys() - index.external
    inside = own & index_of(model).nodes.keys()
    rest = own - inside
    return (
        [i for i in whole.imports if i.importer in rest and i.imported in inside],
        [i for i in whole.imports if i.importer in inside and i.imported in rest],
    )


def _definition_counts(model: Model, components: ComponentMap) -> dict[str, tuple[int, int]]:
    """For each component, how many of its public definitions are abstract, and how many
    it has."""
    counts: dict[str, tuple[int, int]] = defaultdict(lambda: (0, 0))
    for node in model.nodes:
        owner = components.of(node.id) if node.file else None
        if owner is not None:
            abstractions, definitions = counts[owner]
            counts[owner] = (abstractions + node.abstractions, definitions + node.definitions)
    return counts


def _zone_problems(measured: dict[str, Metrics], config: Config) -> list[Problem]:
    rules = config.metrics
    return [
        Problem(
            kind="zone",
            rule=f"{config.table}.metrics.fail_on_zones",
            components=(component,),
            count=0,
            imports=(),
            hint=_zone_hint(component, m),
        )
        for component, m in measured.items()
        if m.zone in rules.fail_on_zones and component not in rules.ignore
    ]


def _zone_hint(component: str, m: Metrics) -> str:
    numbers = f"I={m.instability}, A={m.abstractness}, D={m.distance}"
    if m.zone == "pain":
        return (
            f"{component} is concrete and depended upon ({numbers}). If it changes often, "
            "extract interfaces others can depend on, or move dependents away from its "
            "concrete modules. If it rarely changes, this is fine: ask a human to add it to "
            "the metrics' ignore list."
        )
    return (
        f"{component} is abstract but nothing depends on it ({numbers}): remove unused "
        "abstractions or merge them into the code that implements them."
    )


def _unused(
    edges: dict[Pair, list[Import]], present: tuple[str, ...], config: Config, names: Names
) -> tuple[Pair, ...]:
    """Allowed dependencies no import uses - candidates for tightening the rules (V7).
    A qualified grant is used when an import lands inside the part it names."""
    return tuple(
        (source, target)
        for source, targets in grants(config.allowed)
        if source in present
        for target in sorted(targets)
        if not _uses(edges, source, target, names)
    )


def _uses(edges: dict[Pair, list[Import]], source: str, target: str, names: Names) -> bool:
    if not names.qualified(target):
        return (source, target) in edges
    imports = edges.get((source, owner(target)), [])
    return any(admitted(names.relative(i.imported), (target,)) for i in imports)
