"""Compare the actual dependencies with the rules (requirements C3, C4, G4).

The checker reports; it never fixes. `edges.py` groups the imports by component, this
module holds them against the rules, `notices.py` says what was not checked or does
nothing, and `report.py` is what comes out.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Collection, Iterable, Mapping
from dataclasses import replace

from archview.model.chains import Chain, Place, on_the_way, runtime_first
from archview.model.cycles import find_cycles
from archview.model.graph import Import, Model
from archview.model.index import index_of
from archview.model.metrics import Metrics, metrics
from archview.rules.components import ComponentMap
from archview.rules.config import (
    ALL,
    ALL_COMPONENTS,
    Config,
    ConfigError,
    Forbidden,
    checks_stdlib,
    grants,
    reject_stdlib,
)
from archview.rules.edges import (
    Edges,
    Leftover,
    checked_imports,
    component_edges,
    component_map,
    exemption,
    in_full,
    leftovers,
    present_components,
)
from archview.rules.notices import Checked, notices
from archview.rules.qualified import Names, admitted, names_of, narrowing, owner
from archview.rules.report import Pair, Problem, Report, and_join
from archview.rules.why import cycle_why, pair_why

# Problem kinds between two names: their why sets the two ends' reasons side by side.
PAIR_KINDS = ("not_allowed", "forbidden", "outside", "private")


def check(
    model: Model, config: Config, in_workspace: bool = False, whole: Model | None = None
) -> Report:
    """`model` against `config`. A nested scope passes the `whole` project too, since a
    chain between its children may run through the rest of it (ADR 0035)."""
    whole = checked_imports(whole or model, config)
    model = checked_imports(model, config)
    components = component_map(config, model)
    present = present_components(model, components)
    left = leftovers(model, components)
    _reject_stdlib_targets(whole, model, config, components)
    _reject_outside_sources(model, config)
    names = names_of(config, model, components, present)
    _reject_part_keys(config, names)
    _reject_one_component(whole, config, names)
    _reject_own_parts(config, names)
    read = replace(config, exceptions=in_full(config.exceptions, whole, config.scope))
    edges = component_edges(model, components, read)
    measured = component_metrics(
        model, components, edges.internal, present, config.metrics.threshold
    )
    chained = _ends_of_chains(whole, config, components)

    problems = explained(
        [
            *_by_name(
                [
                    *_rule_problems(edges, present, config, names, left),
                    *_chain_problems(whole, read, components, names, edges.exceptions_used),
                ]
            ),
            *_cycle_problems(edges.internal, present, config),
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


def explained(
    problems: Iterable[Problem], reasons: Mapping[str, str], whole: Collection[str] = ()
) -> list[Problem]:
    """Each problem with why it matters, from the reasons to change of what it ties
    together (ADR 0031): a pair's two ends, a cycle's members. Others get none. `whole`
    names the components and outside packages, which never borrow an owner's reason."""
    if not reasons:
        return list(problems)
    return [replace(p, reason=_why(p, reasons, whole)) for p in problems]


def _why(problem: Problem, reasons: Mapping[str, str], whole: Collection[str]) -> str | None:
    if problem.kind in PAIR_KINDS:
        return pair_why(reasons, problem.components[0], problem.components[1], whole)
    if problem.kind == "cycle":
        return cycle_why(reasons, problem.components, whole)
    return None


def component_metrics(
    model: Model,
    components: ComponentMap,
    edges: dict[Pair, list[Import]],
    present: tuple[str, ...],
    threshold: float,
) -> dict[str, Metrics]:
    abstract = _abstract_flags(model, components)
    importers: dict[str, set[str]] = defaultdict(set)
    imported: dict[str, set[str]] = defaultdict(set)
    for (source, target), imports in edges.items():
        importers[target].update(i.importer for i in imports)
        imported[source].update(i.imported for i in imports)
    return {
        c: metrics(
            len(importers[c]), len(imported[c]), sum(abstract[c]), len(abstract[c]), threshold
        )
        for c in present
    }


def _abstract_flags(model: Model, components: ComponentMap) -> dict[str, list[bool]]:
    """For each component, whether each of its files that has code is abstract."""
    flags: dict[str, list[bool]] = defaultdict(list)
    for node in model.nodes:
        owner = components.of(node.id) if node.file and not node.bare else None
        if owner is not None:
            flags[owner].append(node.abstract)
    return flags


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


def _rule_problems(
    edges: Edges,
    present: tuple[str, ...],
    config: Config,
    names: Names | None = None,
    left: Mapping[str, Leftover] | None = None,
) -> list[Problem]:
    rules = config.all_forbidden()
    parts = [f for f in rules if _qualified_rule(f, names)]
    pairs = _forbidden_pairs([f for f in rules if not _qualified_rule(f, names)], present)
    banned, internal = _forbidden_problems(edges.internal, pairs, parts, config, names)
    banned_outside, outside = _forbidden_problems(edges.outside, pairs, parts, config, names)
    return _by_name(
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
            problems.append(_forbidden(*pair, imports, rule, config.fail_on_violations))
            continue
        found, rest = _part_forbidden(*pair, imports, parts, names, config)
        problems += found
        if rest:
            uncaught[pair] = rest
    return problems, uncaught


def _by_name(problems: list[Problem]) -> list[Problem]:
    return sorted(problems, key=lambda p: (p.components, p.kind))


def _chain_problems(
    whole: Model, config: Config, components: ComponentMap, names: Names, used: set[int]
) -> list[Problem]:
    """The `forbidden` rules with `indirect = true` that a chain of imports breaks: one
    problem per pair, with the imports that leave `from` and lead to `to` through other
    code (ADR 0035). An import with an exception is no step of a chain; `used` gets the
    index of each exception that cuts one."""
    pairs = _indirect_pairs(whole, config, components, names)
    if not pairs:
        return []
    exempt = _exempt(whole, config)
    imports = [i for i in whole.imports if i not in exempt]
    placed = _Placed(whole, components, names)
    rule = f"{config.table}.forbidden"
    problems = []
    for source, target in pairs:
        ends = placed.ends(source, target)
        if exempt:
            used.update(exempt[i] for i in exempt.keys() & on_the_way(whole.imports, *ends))
        if found := runtime_first(imports, *ends):
            problems.append(_leads(source, target, found, rule, config.fail_on_violations))
    return problems


def _exempt(whole: Model, config: Config) -> dict[Import, int]:
    """The imports an exception exempts, each with the index of that exception."""
    hits = ((i, exemption(i, config.exceptions, whole.separator)) for i in whole.imports)
    return {imp: hit for imp, hit in hits if hit is not None}


def _indirect_pairs(
    whole: Model, config: Config, components: ComponentMap, names: Names
) -> tuple[Pair, ...]:
    """The two ends of each rule with `indirect = true`, each pair once."""
    pairs: dict[Pair, None] = {}
    for f in config.forbidden:
        if f.indirect:
            sources = _sources(f, whole, components, names)
            pairs |= dict.fromkeys((source, f.target) for source in sources)
    return tuple(pairs)


def _sources(f: Forbidden, whole: Model, components: ComponentMap, names: Names) -> list[str]:
    """A rule's `from`; `"*"` is every component that imports something, but for the one
    `to` is in."""
    if f.source != ALL_COMPONENTS:
        return [f.source]
    own = None if f.target in index_of(whole).external else names.whole(f.target)
    importing = {components.of(i.importer) for i in whole.imports}
    return sorted(c for c in importing if c is not None and c != own)


class _Placed:
    """Where each module of the whole project is, as the names in a rule see it."""

    def __init__(self, whole: Model, components: ComponentMap, names: Names) -> None:
        self._names = names
        external = index_of(whole).external
        self._component = {
            n.id: components.outside(n.id) if n.id in external else components.of(n.id)
            for n in whole.nodes
        }
        self._inside = {m for m, c in self._component.items() if c and m not in external}

    def ends(self, source: str, target: str) -> tuple[Place, Place]:
        """Where a rule's chains start and where they end. `target` is also a package
        outside the project of that name, and only that package when the component of that
        name is the one `source` is in: a wrapper named after what it wraps."""
        own, to = self._own(source), self._own(target)
        if self._names.whole(source) == self._names.whole(target):
            return own, lambda m: self._outside(m, target)
        if not self._names.qualified(source):
            return own, lambda m: to(m) or self._outside(m, target)
        # `[components]` can make a component of modules below the part `source` names.
        return lambda m: own(m) and not to(m), lambda m: to(m) or self._outside(m, target)

    def _own(self, name: str) -> Place:
        """Whether a module of the project is in the component, or the part of one, `name`."""
        if self._names.qualified(name):
            return lambda m: m in self._inside and admitted(self._names.relative(m), (name,))
        return lambda m: m in self._inside and self._component[m] == name

    def _outside(self, module: str, name: str) -> bool:
        return module not in self._inside and self._component.get(module) == name


def _ends_of_chains(whole: Model, config: Config, components: ComponentMap) -> set[str]:
    """What the indirect rules of `config` name and only the whole project has: to the
    model of a nested scope, a package that other code imports is unknown."""
    rules = [f for f in config.forbidden if f.indirect]
    external = index_of(whole).external
    own = {components.of(n.id) for n in whole.nodes if n.id not in external}
    sources, targets = {f.source for f in rules}, {f.target for f in rules}
    return (sources | targets) & own | targets & external


def _leads(source: str, target: str, found: tuple[Chain, ...], rule: str, fails: bool) -> Problem:
    return Problem(
        kind="forbidden",
        rule=rule,
        components=(source, target),
        count=len(found),
        imports=tuple(c[0] for c in found),
        hint=(
            f"{source} must never reach {target}, not even through other code: drop the "
            "import that starts each chain, or invert one further along (declare the "
            "interface on the importing side, implement it on the other)."
        ),
        fails=fails,
        chains=found,
    )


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
            problems.append(_forbidden(*shown, hit, rule, config.fail_on_violations))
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


def _may(allowed: dict, source: str, target: str) -> bool:
    targets = allowed.get(source, ())
    return targets == ALL or target in targets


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
            f"{component} is {leftover}; its modules belong to "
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


def _forbidden(source: str, target: str, imports: list[Import], rule: str, fails: bool) -> Problem:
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


def _cycle_problems(
    edges: dict[Pair, list[Import]], present: tuple[str, ...], config: Config
) -> list[Problem]:
    problems = []
    for cycle in find_cycles(present, edges):
        members = set(cycle)
        inside = {pair: imps for pair, imps in edges.items() if set(pair) <= members}
        weakest = min(inside, key=lambda pair: (len(inside[pair]), pair))
        problems.append(
            Problem(
                kind="cycle",
                rule=f"{config.table}.fail_on_cycles",
                components=cycle,
                count=len(inside),
                imports=tuple(i for imps in inside.values() for i in imps),
                hint=(
                    f"break the cycle where it is thinnest: {weakest[0]} -> {weakest[1]} "
                    f"({_imports(len(inside[weakest]))}) - invert that dependency or move the code."
                ),
                fails=config.fail_on_cycles,
            )
        )
    return problems


def _imports(count: int) -> str:
    return "1 import" if count == 1 else f"{count} imports"


def _reject_stdlib_targets(
    whole: Model, model: Model, config: Config, components: ComponentMap
) -> None:
    """The extractor drops stdlib imports, so a `to` that names a stdlib module would never
    fire, unless the project has a component of that name (ADR 0011)."""
    if not checks_stdlib(config.language, config.tsconfig):
        return
    own = _own_names(whole, model, config, components)
    prefix = f"{config.path}: " if config.scope else ""
    for f in config.forbidden:
        if f.target not in own and owner(f.target) not in own:
            reject_stdlib(f.target, f"{config.table}.forbidden", prefix)


def _own_names(
    whole: Model, model: Model, config: Config, components: ComponentMap
) -> set[str | None]:
    """The names that mean the project's own code in `config`: its components, those it
    declares before they have modules, and in a nested rules file the project's direct
    children, which `check_scope` says are checked by the rules above."""
    own = {components.of(n.id) for n in model.nodes if n.kind != "external"}
    if whole.project != model.project:
        above = component_map(Config(), whole)
        own |= {above.of(n.id) for n in whole.nodes if n.kind != "external"}
    return own | {*config.components, *(config.allowed or {})}


def _reject_outside_sources(model: Model, config: Config) -> None:
    """`from` always names a component: nothing we can see imports out of a package."""
    for f in config.all_forbidden():
        if f.source in index_of(model).external:
            raise ConfigError(
                f"[{config.table}.{f.origin}] has from = {f.source!r}, a package outside "
                "the project; `from` must name a component"
            )


def _reject_part_keys(config: Config, names: Names) -> None:
    """`[externals]` keys name whole components. What a part of a component may import
    belongs in that component's own rules file, keyed by its children (issue #18), so a
    key that names a part would never fire: a `ConfigError`, as ADR 0018 made it for a
    part `allowed` cannot place."""
    prefix = f"{config.path}: " if config.path else ""
    for key in sorted(config.externals or {}):
        if names.qualified(key):
            whole = owner(key)
            raise ConfigError(
                f"{prefix}[{config.table}.externals] has the key {key!r}, a part of {whole}, "
                f"but its keys name whole components. To say what part of {whole} may import, "
                f"give {whole} a rules file of its own, with an [archview.externals] table "
                f"keyed by {whole}'s children"
            )


def _reject_one_component(whole: Model, config: Config, names: Names) -> None:
    """Rules see the imports between components, so one with both ends in the same
    component would never fire (ADR 0037). A `to` that is also a package outside the
    project is kept: that is what it means in a rule on the component that wraps it."""
    external = index_of(whole).external
    prefix = f"{config.path}: " if config.path else ""
    for f in config.all_forbidden():
        component = names.whole(f.source)
        if component != names.whole(f.target) or f.target in external:
            continue
        if component in names.components:
            raise ConfigError(
                f"{prefix}{_ends(f, config.table)}: both ends are in {component}, and a rule "
                f"checks the imports between components. Put it in a rules file inside {component}"
            )


def _ends(f: Forbidden, table: str) -> str:
    """A rule as its file says it: only `forbidden` has a `from` and a `to` there."""
    if f.origin == "forbidden":
        return f"[[{table}.forbidden]] from = {f.source!r}, to = {f.target!r}"
    return f"[{table}.{f.origin}] {f.source!r} and {f.target!r}"


def _reject_own_parts(config: Config, names: Names) -> None:
    """A grant that names parts limits an importer to them (ADR 0018). On the component
    itself it would limit nothing, as rules do not see the imports inside one."""
    prefix = f"{config.path}: " if config.path else ""
    for component, targets in grants(config.allowed):
        for name in targets:
            if names.qualified(name) and owner(name) == component:
                raise ConfigError(
                    f"{prefix}[{config.table}.allowed.{component}] names {name!r}, a part of "
                    f"{component} itself, and a rule checks the imports between components. Say "
                    f"what {component}'s parts may import in a rules file inside {component}"
                )
