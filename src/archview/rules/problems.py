"""The problems the rules between components find, each with a hint on what to do.

`check.py` runs these on the components of one project, and `workspace.py` on the
packages of a workspace (ADR 0012): both hand over the imports grouped by the pair they
connect, and neither is known here.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Collection, Mapping

from archview.model.cycles import find_cycles
from archview.model.flow import lines_against
from archview.model.graph import Import, Pair
from archview.rules.config import ALL, ALL_COMPONENTS, Config, Forbidden
from archview.rules.edges import Edges, Leftover
from archview.rules.qualified import Names, admitted, narrowing
from archview.rules.report import Problem, and_join, init_only


def rule_problems(
    edges: Edges,
    present: tuple[str, ...],
    config: Config,
    names: Names | None = None,
    left: Mapping[str, Leftover] | None = None,
) -> list[Problem]:
    """What `allowed`, `forbidden` and `externals` say of `edges`. `names` places the parts
    of components that rules name; a workspace places its own and passes none."""
    rules = config.all_forbidden()
    parts = [f for f in rules if _qualified_rule(f, names)]
    pairs = _forbidden_pairs([f for f in rules if not _qualified_rule(f, names)], present)
    banned, internal = _forbidden_problems(edges.internal, pairs, parts, config, names)
    banned_outside, outside = _forbidden_problems(edges.outside, pairs, parts, config, names)
    return by_name(
        [
            *_undeclared_problems(edges.internal, present, config, left or {}),
            *banned,
            *_allowed_problems(internal, config, names),
            *banned_outside,
            *(
                _outside(*p, imps, config)
                for p, imps in outside.items()
                if not _may_reach(*p, config)
            ),
            *_undeclared_externals_problems(edges.outside, config),
        ]
    )


def by_name(problems: list[Problem]) -> list[Problem]:
    """The order a report shows them in: by the components they are about."""
    return sorted(problems, key=lambda p: (p.components, p.kind))


def _undeclared_problems(
    internal: dict[Pair, list[Import]],
    present: tuple[str, ...],
    config: Config,
    left: Mapping[str, Leftover],
) -> list[Problem]:
    """The components an `[allowed]` table does not have."""
    if config.allowed is None:
        return []
    outgoing: dict[str, list[Import]] = defaultdict(list)
    for (source, _), imports in internal.items():
        outgoing[source] += imports
    return [
        _undeclared(component, outgoing[component], config, left.get(component))
        for component in present
        if component not in config.allowed
    ]


def _undeclared(
    component: str, outgoing: list[Import], config: Config, leftover: Leftover | None
) -> Problem:
    table = config.table
    hint = (
        f"{component} is not declared in [{table}.allowed]; a human decides what a new "
        "component may import - ask before adding it."
    )
    if leftover is not None:
        hint = (
            f"{component} is {init_only(leftover.packages)}; its modules belong to "
            f"{and_join(leftover.taken_by)}. It is a component of its own because "
            "it imports or is imported: move that code into one of them, or ask a human "
            f"to declare {component} in [{table}.allowed]."
        )
    return Problem(
        kind="undeclared",
        rule=f"{table}.allowed",
        components=(component,),
        count=len(outgoing),
        imports=tuple(outgoing),
        hint=hint,
        fails=config.fail_on_violations,
    )


def _forbidden_problems(
    grouped: dict[Pair, list[Import]],
    pairs: dict[Pair, Forbidden],
    parts: list[Forbidden],
    config: Config,
    names: Names | None,
) -> tuple[list[Problem], dict[Pair, list[Import]]]:
    """The problems from `forbidden` rules between whole components (`pairs`) or `parts`
    of them, and the imports none of those rules caught."""
    problems: list[Problem] = []
    uncaught = {}
    for pair, imports in grouped.items():
        if pair in pairs:
            rule = f"{config.table}.{pairs[pair].origin}"
            problems.append(forbidden_problem(*pair, imports, rule, config.fail_on_violations))
            continue
        found, rest = _part_forbidden(*pair, imports, parts, names, config)
        problems += found
        if rest:
            uncaught[pair] = rest
    return problems, uncaught


def _qualified_rule(f: Forbidden, names: Names | None) -> bool:
    return names is not None and (names.qualified(f.source) or names.qualified(f.target))


def _forbidden_pairs(rules: list[Forbidden], present: tuple[str, ...]) -> dict[Pair, Forbidden]:
    """`forbidden` rules keyed by pair, with `from = "*"` expanded to every component."""
    pairs: dict[Pair, Forbidden] = {}
    for f in rules:
        sources = present if f.source == ALL_COMPONENTS else (f.source,)
        for source in sources:
            pairs.setdefault((source, f.target), f)
    return pairs


def _part_forbidden(
    source: str,
    target: str,
    imports: list[Import],
    rules: list[Forbidden],
    names: Names | None,
    config: Config,
) -> tuple[list[Problem], list[Import]]:
    """The problems from `forbidden` rules that name a part (`from` or `to` qualified),
    and the imports none of them caught. Each import goes to the first rule it breaks."""
    if names is None:
        return [], imports
    problems = []
    rest = imports
    for f in rules:
        hit = [i for i in rest if _breaks(f, source, target, i, names)]
        if hit:
            shown = (_side(f.source, source, names), _side(f.target, target, names))
            rule = f"{config.table}.{f.origin}"
            problems.append(forbidden_problem(*shown, hit, rule, config.fail_on_violations))
            rest = [i for i in rest if i not in hit]
    return problems, rest


def _side(name: str, component: str, names: Names) -> str:
    """How a problem names one side of a rule: the part when the rule names one."""
    return name if names.qualified(name) else component


def _breaks(f: Forbidden, source: str, target: str, imp: Import, names: Names) -> bool:
    if f.source == ALL_COMPONENTS:
        from_ok = True
    elif names.qualified(f.source):
        from_ok = admitted(names.relative(imp.importer), (f.source,))
    else:
        from_ok = f.source == source
    if names.qualified(f.target):
        return from_ok and admitted(names.relative(imp.imported), (f.target,))
    return from_ok and f.target == target


def forbidden_problem(
    source: str, target: str, imports: list[Import], rule: str, fails: bool
) -> Problem:
    return Problem(
        kind="forbidden",
        rule=rule,
        components=(source, target),
        count=len(imports),
        imports=tuple(imports),
        hint=(
            f"{source} must never depend on {target}: invert the dependency (declare the "
            f"interface in {source}, implement it in {target}) or move the code."
        ),
        fails=fails,
    )


def _allowed_problems(
    grouped: dict[Pair, list[Import]], config: Config, names: Names | None
) -> list[Problem]:
    allowed = config.allowed or {}
    return [
        problem
        for (source, target), imports in grouped.items()
        if source in allowed
        for problem in _beyond_grant(source, target, imports, config, names)
    ]


def _beyond_grant(
    source: str, target: str, imports: list[Import], config: Config, names: Names | None
) -> list[Problem]:
    """`imports` from `source` into `target` against `[allowed]`. A grant that names
    parts of `target` admits only imports that land in those parts."""
    allowed = config.allowed or {}
    parts = narrowing(allowed[source], target, names.known) if names else ()
    if names is None or not parts:
        if _may(allowed, source, target):
            return []
        return [_not_allowed(source, target, imports, allowed, config)]
    return [
        not_allowed_part(source, reached, imps, parts, config)
        for reached, imps in _outside_parts(target, imports, parts, names)
    ]


def _outside_parts(
    target: str, imports: list[Import], parts: tuple[str, ...], names: Names
) -> list[tuple[str, list[Import]]]:
    """The imports that land in none of `parts`, by the part of `target` they do land in."""
    outside: dict[str, list[Import]] = defaultdict(list)
    for imp in imports:
        if not admitted(names.relative(imp.imported), parts):
            outside[names.reached(imp.imported, target)].append(imp)
    return sorted(outside.items())


def _may(allowed: dict, source: str, target: str) -> bool:
    targets = allowed.get(source, ())
    return targets == ALL or target in targets


def _not_allowed(
    source: str, target: str, imports: list[Import], allowed: dict, config: Config
) -> Problem:
    if _may(allowed, target, source):
        hint = (
            f"{target} may depend on {source}, so this import runs against the declared "
            f"direction: invert it (declare the interface {source} needs inside {source}, "
            f"implement it in {target}) or move the code that needs {target} out of {source}."
        )
    else:
        may = ", ".join(allowed[source]) or "nothing"
        hint = (
            f"{source} may import only: {may}. Move the code that needs {target}, go through "
            "an allowed component, or ask a human to change the rule."
        )
    return Problem(
        kind="not_allowed",
        rule=f"{config.table}.allowed.{source}",
        components=(source, target),
        count=len(imports),
        imports=tuple(imports),
        hint=hint,
        fails=config.fail_on_violations,
    )


def not_allowed_part(
    source: str, target: str, imports: list[Import], parts: tuple[str, ...], config: Config
) -> Problem:
    """An import into a part of a component or package that `source`'s grant leaves out."""
    return Problem(
        kind="not_allowed",
        rule=f"{config.table}.allowed.{source}",
        components=(source, target),
        count=len(imports),
        imports=tuple(imports),
        hint=(
            f"{source} may import only: {', '.join(parts)}. Move the code that needs {target}, "
            "go through an allowed component, or ask a human to change the rule."
        ),
        fails=config.fail_on_violations,
    )


def _may_reach(source: str, target: str, config: Config) -> bool:
    """Whether `[externals]` lets `source` import the package `target`: it says nothing of
    a component that is not a key."""
    externals = config.externals or {}
    return source not in externals or _may(externals, source, target)


def _outside(source: str, target: str, imports: list[Import], config: Config) -> Problem:
    table = config.table
    may = ", ".join((config.externals or {})[source]) or "nothing outside the project"
    return Problem(
        kind="outside",
        rule=f"{table}.externals.{source}",
        components=(source, target),
        count=len(imports),
        imports=tuple(imports),
        hint=(
            f"{source} may reach {may}. Declare {target} in [{table}.externals].{source}, "
            f"or define the interface {source} needs inside {source} and let another "
            "component depend on the package."
        ),
        fails=config.fail_on_violations,
    )


def _undeclared_externals_problems(
    outside: dict[Pair, list[Import]], config: Config
) -> list[Problem]:
    """Closed mode (`externals_undeclared = "error"`): every component that reaches
    outside the project must be a key of `[table.externals]`, exactly as `allowed`
    requires a component to be declared (issue #5)."""
    if config.externals_undeclared != "error":
        return []
    externals = config.externals or {}
    by_component: dict[str, list[Import]] = defaultdict(list)
    for (source, _target), imports in outside.items():
        if source not in externals:
            by_component[source] += imports
    return [
        _undeclared_externals(component, imports, config)
        for component, imports in sorted(by_component.items())
    ]


def _undeclared_externals(component: str, imports: list[Import], config: Config) -> Problem:
    """`imports` arrives concatenated across every outside target `component` reaches,
    grouped by (source, target) pair sorted alphabetically by target - not by line -
    so it is re-sorted by file and line here for a reading order that matches the
    file, not the alphabet (N1, Fix 6, review)."""
    ordered = sorted(imports, key=lambda i: (i.file, i.line))
    return Problem(
        kind="undeclared_externals",
        rule=f"{config.table}.externals",
        components=(component,),
        count=len(ordered),
        imports=tuple(ordered),
        hint=(
            f"{component} reaches outside the project but is not declared in "
            f"[{config.table}.externals]; add {component} = [] there, or list what it may "
            "import if some of it is legitimate."
        ),
        fails=config.fail_on_violations,
    )


def cycle_problems(
    edges: dict[Pair, list[Import]],
    present: tuple[str, ...],
    config: Config,
    planned: Collection[Import] = (),
) -> list[Problem]:
    against = lines_against(present, edges, planned)
    problems = []
    for cycle in find_cycles(present, edges):
        members = set(cycle)
        inside = {pair: imps for pair, imps in edges.items() if set(pair) <= members}
        weakest = min(against & inside.keys(), key=lambda pair: (len(inside[pair]), pair))
        problems.append(
            Problem(
                kind="cycle",
                rule=f"{config.table}.fail_on_cycles",
                components=cycle,
                count=len(inside),
                imports=tuple(i for imps in inside.values() for i in imps),
                hint=(
                    f"to break the cycle, start with {weakest[0]} -> {weakest[1]} "
                    f"({_imports(len(inside[weakest]))}) - invert that dependency or move the code."
                ),
                fails=config.fail_on_cycles,
            )
        )
    return problems


def _imports(count: int) -> str:
    return "1 import" if count == 1 else f"{count} imports"
