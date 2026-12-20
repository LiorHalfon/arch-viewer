"""Compare the actual dependencies with the rules (requirements C3, C4, G4).

The checker reports; it never fixes. Every problem carries the rule it breaks, the
components, the concrete imports behind it and a one-line remedy hint written for
an agent with a small context budget.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field, replace
from typing import Literal

from archview.model.chains import Chain, Place, on_the_way, runtime_first
from archview.model.cycles import find_cycles
from archview.model.flow import lines_against
from archview.model.graph import UNREADABLE_FILE, ExtractionWarning, Import, Model
from archview.model.index import own_modules
from archview.model.metrics import Metrics, metrics
from archview.model.names import within
from archview.model.patterns import below, matches_name
from archview.rules.components import ComponentMap
from archview.rules.config import (
    ALL,
    ALL_COMPONENTS,
    EXCEPTION_KINDS,
    Config,
    ConfigError,
    Exemption,
    Forbidden,
    checks_stdlib,
    reject_stdlib,
)
from archview.rules.qualified import (
    Names,
    admitted,
    names_of,
    narrowing,
    owner,
    part,
    places,
    rule_names,
)
from archview.rules.why import cycle_why, pair_why

ProblemKind = Literal[
    "not_allowed",
    "forbidden",
    "undeclared",
    "cycle",
    "zone",
    "outside",
    "private",
    "undeclared_externals",
]
Pair = tuple[str, str]
# Problem kinds between two names: their why sets the two ends' reasons side by side.
PAIR_KINDS = ("not_allowed", "forbidden", "outside", "private")
# How an extractor warning reads in the report; the viewer uses the same words.
WARNING_LABELS = {
    "dynamic_import": "dynamic import",
    "unresolved_import": "unresolved import",
    UNREADABLE_FILE: "unreadable file",
}


@dataclass(frozen=True, slots=True)
class Problem:
    kind: ProblemKind
    rule: str
    components: tuple[str, ...]
    count: int
    imports: tuple[Import, ...]
    hint: str
    fails: bool = True
    baselined: int = 0
    # Why the rule matters: each end's reason to change, composed (ADR 0031).
    reason: str | None = None
    # For a rule with `indirect = true`: the chain each of `imports` starts, in the same
    # order (ADR 0035). Empty for a problem with direct imports.
    chains: tuple[Chain, ...] = ()


@dataclass(frozen=True, slots=True)
class Notice:
    kind: str
    message: str


@dataclass(frozen=True, slots=True)
class Report:
    project: str
    components: tuple[str, ...]
    problems: tuple[Problem, ...]
    warnings: tuple[Notice, ...]
    metrics: dict[str, Metrics] = field(default_factory=dict)
    unused: tuple[Pair, ...] = ()
    # (rules file path as shown, report) for each nested rules file under this project
    scopes: tuple[tuple[str, Report], ...] = ()

    @property
    def failing(self) -> int:
        return sum(p.fails for p in self.problems) + sum(r.failing for _, r in self.scopes)

    @property
    def failed(self) -> bool:
        return self.failing > 0

    @property
    def unread(self) -> int:
        """How many files nothing is known of, so that a pass can say what it is worth."""
        return sum(w.kind == UNREADABLE_FILE for w in self.warnings)


@dataclass(frozen=True, slots=True)
class WorkspaceReport:
    """A workspace's check: each package's own report, plus the rules between them.

    Pure report data - nothing here references `workspace.py`, so `render/check.py`
    and its siblings can render `between` (an ordinary `Report`) without depending on
    `workspace`, `project` or `extract`.
    """

    name: str
    packages: tuple[tuple[str, Report], ...]
    between: Report

    @property
    def failed(self) -> bool:
        return self.between.failed or any(report.failed for _, report in self.packages)


def component_map(config: Config, model: Model, fold: bool = False) -> ComponentMap:
    """The components `config` defines on `model`. With `fold`, the modules directly in
    the project join its own root module's component (`cycles --fold-root-modules`)."""
    return ComponentMap(
        model.project,
        model.separator,
        config.components,
        frozenset(config.ignored),
        _extra_roots(model),
        base=config.scope,
        folded=own_modules(model, model.project) if fold else frozenset(),
    )


def _extra_roots(model: Model) -> frozenset[str]:
    """The extra top-level packages `build_model` graphed alongside the project
    (issue #10): an internal node with no parent that is not the project itself -
    exactly as `Node.parent` is `None` for the project's own root (ADR 0006)."""
    return frozenset(
        n.id
        for n in model.nodes
        if n.parent is None and n.kind != "external" and n.id != model.project
    )


@dataclass(frozen=True, slots=True)
class Edges:
    """Imports grouped by the pair they connect, split by whether the target is inside."""

    internal: dict[Pair, list[Import]]
    outside: dict[Pair, list[Import]]
    exceptions_used: set[int]


def component_edges(model: Model, components: ComponentMap, config: Config | None = None) -> Edges:
    """Imports grouped by the components they connect, minus exempted ones.

    `outside` holds the imports whose target is an external node; `exceptions_used`
    holds the indexes of the exceptions that exempted something, so unused ones
    can be reported.
    """
    exemptions = config.exceptions if config else ()
    external = _external(model)
    internal: dict[Pair, list[Import]] = defaultdict(list)
    outside: dict[Pair, list[Import]] = defaultdict(list)
    used: set[int] = set()
    for imp in model.imports:
        pair = _pair(imp, components, external)
        if pair is None:
            continue
        hit = _exemption(imp, exemptions, model.separator)
        if hit is not None:
            used.add(hit)
            continue
        bucket = outside if imp.imported in external else internal
        bucket[pair].append(imp)
    return Edges(dict(sorted(internal.items())), dict(sorted(outside.items())), used)


def _pair(imp: Import, components: ComponentMap, external: set[str]) -> Pair | None:
    """(source component, target) for an import the rules care about, else None."""
    source = components.of(imp.importer)
    if source is None:
        return None
    if imp.imported in external:
        target = components.outside(imp.imported)
        return None if target is None else (source, target)
    target = components.of(imp.imported)
    return None if target is None or target == source else (source, target)


def _external(model: Model) -> set[str]:
    return {n.id for n in model.nodes if n.kind == "external"}


def _in_full(
    exceptions: tuple[Exemption, ...], whole: Model, scope: str | None
) -> tuple[Exemption, ...]:
    """A nested rules file's exceptions, each pattern read below its `scope` (issue #22),
    or in full when it matches no module there: an import may be of a package outside the
    project, and a step of a chain may lie anywhere in the project (ADR 0035)."""
    if scope is None:
        return exceptions
    sep = whole.separator
    nodes = [n.id for n in whole.nodes]

    def full(pattern: str) -> str:
        inside = below(pattern, scope, sep)
        return inside if any(matches_name(inside, n, sep) for n in nodes) else pattern

    return tuple(
        replace(e, importer=full(e.importer), imported=full(e.imported)) for e in exceptions
    )


def _exemption(imp: Import, exemptions, sep: str) -> int | None:
    """The index of the first exception that exempts `imp`."""
    for index, e in enumerate(exemptions):
        if (
            matches_name(e.importer, imp.importer, sep)
            and matches_name(e.imported, imp.imported, sep)
            and (e.kind is None or EXCEPTION_KINDS[e.kind](imp))
        ):
            return index
    return None


@dataclass(frozen=True, slots=True)
class Leftover:
    """A component left with nothing but the `__init__` of `packages` once the modules
    below them went to other components, `taken_by` (issue #23)."""

    packages: tuple[str, ...]
    taken_by: tuple[str, ...]


def leftovers(model: Model, components: ComponentMap) -> dict[str, Leftover]:
    """The components that own only package roots, with other components owning modules
    below them: what is left of a package split into components."""
    sep = model.separator
    owner = {n.id: components.of(n.id) for n in model.nodes if n.file and n.id != model.project}
    roots: dict[str, list[str]] = defaultdict(list)
    plain: set[str] = set()
    for node in model.nodes:
        component = owner.get(node.id)
        if component is None:
            continue
        if node.kind == "package":
            roots[component].append(node.id)
        else:
            plain.add(component)
    found = {}
    for component, packages in sorted(roots.items()):
        if component in plain:
            continue
        taken = {
            other
            for module, other in owner.items()
            if other not in (component, None) and any(within(module, p, sep) for p in packages)
        }
        if taken:
            found[component] = Leftover(tuple(packages), tuple(sorted(taken)))
    return found


def present_components(model: Model, components: ComponentMap) -> tuple[str, ...]:
    """Components that own at least one file. The project's own root module, and what
    is left of a package split into components (`leftovers`), count only if they import
    or are imported."""
    found = {components.of(n.id) for n in model.nodes if n.file and n.id != model.project}
    touched = {components.of(i.importer) for i in model.imports} | {
        components.of(i.imported) for i in model.imports
    }
    found -= set(leftovers(model, components)) - touched
    if components.of(model.project) in touched:
        found.add(components.of(model.project))
    found.discard(None)
    return tuple(sorted(found))  # type: ignore[arg-type]


def checked_imports(model: Model, config: Config) -> Model:
    """The model as the rules see it: TYPE_CHECKING imports dropped unless included (A4)."""
    if config.type_checking_imports == "include":
        return model
    return replace(model, imports=tuple(i for i in model.imports if not i.type_checking))


def check(
    model: Model,
    config: Config,
    in_workspace: bool = False,
    whole: Model | None = None,
    planned: Collection[Import] = (),
) -> Report:
    """`model` against `config`. A nested scope passes the `whole` project too, since a
    chain between its children may run through the rest of it (ADR 0035). `planned` are
    the imports a plan added: a cycle's hint prefers to name one that closes the loop."""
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
    read = replace(config, exceptions=_in_full(config.exceptions, whole, config.scope))
    edges = component_edges(model, components, read)
    table = config.table
    measured = component_metrics(
        model, components, edges.internal, present, config.metrics.threshold
    )

    problems = explained(
        [
            *_by_name(
                [
                    *_rule_problems(edges, present, config, table, names, left),
                    *_chain_problems(whole, read, components, names, edges.exceptions_used),
                ]
            ),
            *_cycle_problems(edges.internal, present, config, table, planned),
            *_zone_problems(measured, config, table),
        ],
        config.change_reason,
        whole={*present, *_ends_of_chains(whole, config, components), *_external(model)},
    )
    warnings = _warnings(
        model, config, components, present, edges, table, in_workspace, names, left, whole
    )
    return Report(
        model.project,
        present,
        tuple(problems),
        tuple(warnings),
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


def no_change_reason(missing: list[str], total: int, noun: str = "component") -> Notice:
    """The components (or a workspace's packages) a rules file with `[change_reason]`
    leaves without one: shown, never failing, since a reason to change is optional."""
    verb = "has" if len(missing) == 1 else "have"
    return Notice(
        "no_change_reason",
        f"{len(missing)} of {total} {noun}s {verb} no change_reason: {', '.join(missing)}",
    )


def component_metrics(
    model: Model,
    components: ComponentMap,
    edges: dict[Pair, list[Import]],
    present: tuple[str, ...],
    threshold: float,
) -> dict[str, Metrics]:
    coded: dict[str, list[bool]] = defaultdict(list)
    for node in model.nodes:
        owner = components.of(node.id) if node.file and not node.bare else None
        if owner is not None:
            coded[owner].append(node.abstract)
    result = {}
    for c in present:
        ca = {i.importer for (_, t), imps in edges.items() if t == c for i in imps}
        ce = {i.imported for (s, _), imps in edges.items() if s == c for i in imps}
        result[c] = metrics(len(ca), len(ce), sum(coded[c]), len(coded[c]), threshold)
    return result


def _unused(
    edges: dict[Pair, list[Import]],
    present: tuple[str, ...],
    config: Config,
    names: Names | None = None,
):
    """Allowed dependencies no import uses - candidates for tightening the rules (V7).
    A qualified grant is used when an import lands inside the part it names."""
    if config.allowed is None:
        return ()
    return tuple(
        (source, target)
        for source, targets in sorted(config.allowed.items())
        if targets != ALL and source in present
        for target in sorted(targets)
        if not _uses(edges, source, target, names)
    )


def _uses(edges: dict[Pair, list[Import]], source: str, target: str, names: Names | None) -> bool:
    if names is None or not names.qualified(target):
        return (source, target) in edges
    imports = edges.get((source, owner(target)), [])
    return any(admitted(names.relative(i.imported), (target,)) for i in imports)


def _zone_problems(measured: dict[str, Metrics], config: Config, table: str) -> list[Problem]:
    rules = config.metrics
    return [
        Problem(
            kind="zone",
            rule=f"{table}.metrics.fail_on_zones",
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
    table: str,
    names: Names | None = None,
    left: Mapping[str, Leftover] | None = None,
) -> list[Problem]:
    plain = [f for f in config.all_forbidden() if not _qualified_rule(f, names)]
    parts = [f for f in config.all_forbidden() if _qualified_rule(f, names)]
    forbidden = _forbidden_pairs(plain, present)
    allowed = config.allowed
    fails = config.fail_on_violations
    problems: list[Problem] = []
    if allowed is not None:
        for component in present:
            if component not in allowed:
                outgoing = [
                    i for (s, _), imps in edges.internal.items() if s == component for i in imps
                ]
                leftover = (left or {}).get(component)
                problems.append(_undeclared(component, outgoing, table, fails, leftover))
    for (source, target), imports in edges.internal.items():
        if (source, target) in forbidden:
            origin = forbidden[(source, target)].origin
            problems.append(_forbidden(source, target, imports, f"{table}.{origin}", fails))
            continue
        found, rest = _part_forbidden(source, target, imports, parts, names, config)
        problems += found
        if rest and allowed is not None and source in allowed:
            problems += _allowed_problems(source, target, rest, config, names)
    problems += _outside_problems(edges.outside, forbidden, parts, config, names)
    problems += _undeclared_externals_problems(edges.outside, config, table)
    return _by_name(problems)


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
    exempt = {
        i: hit
        for i in whole.imports
        if (hit := _exemption(i, config.exceptions, whole.separator)) is not None
    }
    imports = [i for i in whole.imports if i not in exempt]
    placed = _Placed(whole, components, names)
    rule = f"{config.table}.forbidden"
    problems = []
    for source, target in pairs:
        ends = placed.ends(source, target)
        if exempt:
            used |= {exempt[i] for i in on_the_way(whole.imports, *ends) if i in exempt}
        if found := runtime_first(imports, *ends):
            problems.append(_leads(source, target, found, rule, config.fail_on_violations))
    return problems


def _indirect_pairs(
    whole: Model, config: Config, components: ComponentMap, names: Names
) -> tuple[Pair, ...]:
    """The two ends of each rule with `indirect = true`; `from = "*"` is every component
    that imports something, but for the one `to` is in."""
    external = _external(whole)
    importing = sorted({c for i in whole.imports if (c := components.of(i.importer))})
    pairs: dict[Pair, None] = {}
    for f in config.forbidden:
        if not f.indirect:
            continue
        if f.source != ALL_COMPONENTS:
            pairs[(f.source, f.target)] = None
            continue
        own = None if f.target in external else names.whole(f.target)
        pairs |= {(source, f.target): None for source in importing if source != own}
    return tuple(pairs)


class _Placed:
    """Where each module of the whole project is, as the names in a rule see it."""

    def __init__(self, whole: Model, components: ComponentMap, names: Names) -> None:
        self._names = names
        external = _external(whole)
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
    own = {components.of(n.id) for n in whole.nodes if n.kind != "external"}
    return {name for f in rules for name in (f.source, f.target) if name in own} | (
        {f.target for f in rules} & _external(whole)
    )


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
            shown_source = f.source if names.qualified(f.source) else source
            shown_target = f.target if names.qualified(f.target) else target
            rule = f"{config.table}.{f.origin}"
            problems.append(
                _forbidden(shown_source, shown_target, hit, rule, config.fail_on_violations)
            )
            rest = [i for i in rest if i not in hit]
    return problems, rest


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
    source: str, target: str, imports: list[Import], config: Config, names: Names | None
) -> list[Problem]:
    """`imports` from `source` into `target` against `[allowed]`. A grant that names
    parts of `target` admits only imports that land in those parts."""
    allowed = config.allowed or {}
    table = config.table
    fails = config.fail_on_violations
    parts = narrowing(allowed[source], target, names.known) if names else ()
    if not names or not parts:
        if _may(allowed, source, target):
            return []
        return [_not_allowed(source, target, imports, allowed, table, fails)]
    outside: dict[str, list[Import]] = defaultdict(list)
    for imp in imports:
        if not admitted(names.relative(imp.imported), parts):
            outside[names.reached(imp.imported, target)].append(imp)
    return [
        not_allowed_part(source, reached, imps, parts, table, fails)
        for reached, imps in sorted(outside.items())
    ]


def _outside_problems(
    outside: dict[Pair, list[Import]],
    forbidden: dict[Pair, Forbidden],
    parts: list[Forbidden],
    config: Config,
    names: Names | None,
) -> list[Problem]:
    externals = config.externals
    table = config.table
    fails = config.fail_on_violations
    problems = []
    for (source, target), imports in outside.items():
        if (source, target) in forbidden:
            origin = forbidden[(source, target)].origin
            problems.append(_forbidden(source, target, imports, f"{table}.{origin}", fails))
            continue
        found, rest = _part_forbidden(source, target, imports, parts, names, config)
        problems += found
        if (
            rest
            and externals is not None
            and source in externals
            and not _may(externals, source, target)
        ):
            problems.append(_outside(source, target, rest, externals, table, fails))
    return problems


def _outside(
    source: str, target: str, imports: list[Import], externals: dict, table: str, fails: bool
) -> Problem:
    may = ", ".join(externals[source]) or "nothing outside the project"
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
        fails=fails,
    )


def _undeclared_externals_problems(
    outside: dict[Pair, list[Import]], config: Config, table: str
) -> list[Problem]:
    """Closed mode (`externals_undeclared = "error"`): every component that reaches
    outside the project must be a key of `[table.externals]`, exactly as `allowed`
    requires a component to be declared (issue #5)."""
    if config.externals_undeclared != "error":
        return []
    externals = config.externals or {}
    fails = config.fail_on_violations
    by_component: dict[str, list[Import]] = defaultdict(list)
    for (source, _target), imports in outside.items():
        if source not in externals:
            by_component[source] += imports
    return [
        _undeclared_externals(component, imports, table, fails)
        for component, imports in sorted(by_component.items())
    ]


def _undeclared_externals(
    component: str, imports: list[Import], table: str, fails: bool
) -> Problem:
    """`imports` arrives concatenated across every outside target `component` reaches,
    grouped by (source, target) pair sorted alphabetically by target - not by line -
    so it is re-sorted by file and line here for a reading order that matches the
    file, not the alphabet (N1, Fix 6, review)."""
    ordered = sorted(imports, key=lambda i: (i.file, i.line))
    return Problem(
        kind="undeclared_externals",
        rule=f"{table}.externals",
        components=(component,),
        count=len(ordered),
        imports=tuple(ordered),
        hint=(
            f"{component} reaches outside the project but is not declared in "
            f"[{table}.externals]; add {component} = [] there, or list what it may "
            "import if some of it is legitimate."
        ),
        fails=fails,
    )


def _may(allowed: dict, source: str, target: str) -> bool:
    targets = allowed.get(source, ())
    return targets == ALL or target in targets


def _undeclared(
    component: str,
    outgoing: list[Import],
    table: str,
    fails: bool,
    leftover: Leftover | None = None,
) -> Problem:
    hint = (
        f"{component} is not declared in [{table}.allowed]; a human decides what a new "
        "component may import - ask before adding it."
    )
    if leftover is not None:
        hint = (
            f"{component} is {_only_init(leftover)}; its modules belong to "
            f"{_and_join(list(leftover.taken_by))}. It is a component of its own because "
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
        fails=fails,
    )


def _only_init(leftover: Leftover) -> str:
    return f"only the __init__ of {_and_join(list(leftover.packages))}"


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
    source: str, target: str, imports: list[Import], allowed: dict, table: str, fails: bool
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
        rule=f"{table}.allowed.{source}",
        components=(source, target),
        count=len(imports),
        imports=tuple(imports),
        hint=hint,
        fails=fails,
    )


def not_allowed_part(
    source: str,
    target: str,
    imports: list[Import],
    parts: tuple[str, ...],
    table: str,
    fails: bool,
) -> Problem:
    """An import into a part of a component or package that `source`'s grant leaves out."""
    return Problem(
        kind="not_allowed",
        rule=f"{table}.allowed.{source}",
        components=(source, target),
        count=len(imports),
        imports=tuple(imports),
        hint=(
            f"{source} may import only: {', '.join(parts)}. Move the code that needs {target}, "
            "go through an allowed component, or ask a human to change the rule."
        ),
        fails=fails,
    )


def _cycle_problems(
    edges: dict[Pair, list[Import]],
    present: tuple[str, ...],
    config: Config,
    table: str,
    planned: Collection[Import] = (),
) -> list[Problem]:
    against = lines_against(present, edges, planned)
    problems = []
    for cycle in find_cycles(present, edges):
        members = set(cycle)
        inside = {pair: imps for pair, imps in edges.items() if set(pair) <= members}
        weakest = min(
            (pair for pair in inside if pair in against),
            key=lambda pair: (len(inside[pair]), pair),
        )
        problems.append(
            Problem(
                kind="cycle",
                rule=f"{table}.fail_on_cycles",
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
    external = {n.id for n in model.nodes if n.kind == "external"}
    for f in config.all_forbidden():
        if f.source in external:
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
    external = _external(whole)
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
    for component, targets in sorted((config.allowed or {}).items()):
        for name in () if targets == ALL else targets:
            if names.qualified(name) and owner(name) == component:
                raise ConfigError(
                    f"{prefix}[{config.table}.allowed.{component}] names {name!r}, a part of "
                    f"{component} itself, and a rule checks the imports between components. Say "
                    f"what {component}'s parts may import in a rules file inside {component}"
                )


def _partial_externals_warnings(edges: Edges, config: Config, table: str) -> list[Notice]:
    """`[table.externals]` reads as a fence but is an opt-in allow-list: a component
    that is not a key is unconstrained. Flag this only for a package the table already
    names - so a repo with thirty third-party dependencies and two constrained
    components gets at most two lines, not thirty (issue #5). A component that is a
    key but omits the package is already constrained and fails properly; it is not
    this notice's business.

    One notice per *package*, not per (key, package) pair: two keys granting the same
    package used to repeat the same unconstrained-importer list verbatim, once per
    key. Repetitive warnings train people to ignore warnings, which is the failure
    this notice exists to fix - so the notice names every granting key once.

    Silent under `externals_undeclared = "error"`: closed mode already fails every
    unconstrained importer this notice would name, as `undeclared_externals`, and the
    notice's own last sentence ("only components named in [table.externals] are
    checked") is exactly what closed mode stops being true. The table cannot be
    partial when it is closed.
    """
    if config.externals_undeclared == "error":
        return []
    externals = config.externals or {}
    importers = _importers_by_package(edges)
    warnings = []
    for package in _named_packages(externals):
        unconstrained = sorted(c for c in importers.get(package, ()) if c not in externals)
        if not unconstrained:
            continue
        keys = sorted(
            key for key, targets in externals.items() if targets != ALL and package in targets
        )
        warnings.append(_partial_externals(table, keys, package, unconstrained))
    return warnings


def _named_packages(externals: dict[str, tuple[str, ...] | str]) -> list[str]:
    """Every package a value in `externals` names, sorted - never `ALL`, which names
    no package in particular."""
    return sorted({name for targets in externals.values() if targets != ALL for name in targets})


def _importers_by_package(edges: Edges) -> dict[str, list[str]]:
    """Every package outside the project, mapped to the components that import it -
    `component_edges`' `outside` bucket, regrouped by target instead of by pair."""
    by_package: dict[str, list[str]] = defaultdict(list)
    for source, target in edges.outside:
        by_package[target].append(source)
    return by_package


def _and_join(items: list[str]) -> str:
    """`["a"]` -> "a", `["a", "b"]` -> "a and b", `["a", "b", "c"]` -> "a, b, and c" -
    an Oxford "and" so a serial comma before a trailing "but" cannot be misread as one
    more item in the list (Fix 9, review)."""
    if len(items) <= 1:
        return items[0] if items else ""
    if len(items) == 2:
        return f"{items[0]} and {items[1]}"
    return f"{', '.join(items[:-1])}, and {items[-1]}"


def _partial_externals(
    table: str, keys: list[str], package: str, unconstrained: list[str]
) -> Notice:
    grantors = _and_join(keys)
    who = _and_join(unconstrained)
    plural = len(unconstrained) > 1
    verb, be = ("also import", "are") if plural else ("also imports", "is")
    return Notice(
        "partial_externals",
        f"[{table}.externals] allows {package} for {grantors}, but {who} {verb} it and {be} "
        f"unconstrained; only components named in [{table}.externals] are checked",
    )


def _unused_exception_message(e: Exemption) -> str:
    """An exception `kind` narrows on purpose - it excluding every import between
    the pair is the feature working, not the exception going stale. Telling the
    user to "remove it" is only right for `kind is None`; a narrowed exception gets
    its own wording so the report does not steer someone into undoing the very
    narrowing they asked for (Fix 5, review)."""
    if e.kind is None:
        return f"exception {e.importer} -> {e.imported} matches no import; remove it"
    readable = e.kind.replace("_", "-")
    return (
        f"exception {e.importer} -> {e.imported} matches no {e.kind} import; "
        f"the pair is imported, but not {readable}"
    )


def _warnings(
    model: Model,
    config: Config,
    components: ComponentMap,
    present: tuple[str, ...],
    edges: Edges,
    table: str,
    in_workspace: bool = False,
    names: Names | None = None,
    left: Mapping[str, Leftover] | None = None,
    whole: Model | None = None,
) -> list[Notice]:
    external = _external(model)
    chained = _ends_of_chains(whole or model, config, components)
    left = left or {}
    known_components = set(present)
    # `allowed` is consulted only for `edges.internal` pairs (`_rule_problems`), where
    # both sides are components: an outside name or "*" there is a rule that can never
    # fire, so it must not be treated as known the way `forbidden` legitimately is.
    known = known_components | external | {ALL_COMPONENTS}
    placed = names.qualified if names else lambda _: False
    warnings = []
    if config.allowed is None:
        warnings.append(
            Notice(
                "no_rules",
                f"no [{table}.allowed] table: only cycles are checked; "
                "run `archview init` to write one",
            )
        )
    for component, targets in sorted((config.allowed or {}).items()):
        for name in [component] + ([] if targets == ALL else list(targets)):
            if name not in known_components and not placed(name):
                what = (
                    f"is {_only_init(left[name])}; it needs no rule while "
                    "it imports nothing and nothing imports it"
                    if name in left
                    else "has no modules"
                )
                warnings.append(
                    Notice(
                        "unknown_component",
                        f"[{table}.allowed.{component}] names {name!r}, which {what}",
                    )
                )
    for component, targets in sorted((config.externals or {}).items()):
        if component not in present:
            warnings.append(
                Notice(
                    "unknown_component",
                    f"[{table}.externals.{component}] names {component!r}, which has no modules",
                )
            )
        for name in [] if targets == ALL else targets:
            if name not in external:
                warnings.append(
                    Notice(
                        "unknown_component",
                        f"[{table}.externals.{component}] names {name!r}, which nothing imports",
                    )
                )
    warnings += _partial_externals_warnings(edges, config, table)
    warnings += _stray_reasons(config, model, components, {*present, *external, *chained}, names)
    missing = [c for c in present if c not in config.change_reason]
    if config.change_reason and missing:
        warnings.append(no_change_reason(missing, len(present)))
    for f in config.all_forbidden():
        # A literal `forbidden` rule whose *target* is absent from the graph is the ban
        # working: the name is missing precisely because nobody imports it (issue #5).
        # Warning there trains people to ignore warnings. The *source* is different - a
        # `from` that names nothing can never fire, so it is still a typo. Rules derived
        # from `layers`/`independent` name components on both sides, so both still warn.
        checked = (f.source,) if f.origin == "forbidden" else (f.source, f.target)
        for name in checked:
            if name not in known | (chained - _external(whole or model)) and not placed(name):
                warnings.append(
                    Notice(
                        "unknown_component",
                        f"[{table}.{f.origin}] names {name!r}, which has no modules",
                    )
                )
    if config.public is not None and not in_workspace:
        warnings.append(
            Notice(
                "public_ignored",
                f"[{table}] public only constrains imports from other packages in a "
                "workspace; it has no effect here",
            )
        )
    for index, e in enumerate(config.exceptions):
        if index not in edges.exceptions_used:
            warnings.append(Notice("unused_exception", _unused_exception_message(e)))
    warnings += [unchecked(w) for w in model.warnings]
    modules = [n.id for n in model.nodes]
    where = f" below {config.scope}" if config.scope else ""
    for name, pattern in components.unmatched_patterns(modules):
        warnings.append(
            Notice(
                "unmatched_pattern",
                f"[{table}.components.{name}] pattern {pattern!r} matches no module{where}",
            )
        )
    return _dedupe(warnings)


def unchecked(w: ExtractionWarning) -> Notice:
    """What the extractor could not follow or read, as a line of the report."""
    where = f"{w.file}:{w.line} {w.text}".rstrip()
    label = WARNING_LABELS.get(w.kind, w.kind.replace("_", " "))
    target = f" ({w.target})" if w.target else ""
    what = ", so its imports are" if w.kind == UNREADABLE_FILE else " is"
    return Notice(w.kind, f"{where}: {label}{target}{what} not checked")


def _stray_reasons(
    config: Config,
    model: Model,
    components: ComponentMap,
    known: Collection[str],
    names: Names | None,
) -> list[Notice]:
    """`[change_reason]` keys no problem of this rules file can name: a typo, or a part
    deeper than a problem shows one, such as the root file explaining a nested scope."""
    used = rule_names(config)
    notices = []
    for name in sorted(config.change_reason):
        if name in known:
            continue
        said = f"[{config.table}.change_reason] names {name!r}, which"
        if names is None or not places(name, names, model, components):
            notices.append(
                Notice(
                    "unknown_component",
                    f"{said} is no component here and no package imported from outside",
                )
            )
        elif name != part(name) and name not in used:
            notices.append(
                Notice(
                    "unknown_component",
                    f"{said} no problem here can name: a part shows as its component and one "
                    f"part below it ({part(name)!r}); explain what lies deeper in a rules file "
                    "closer to it",
                )
            )
    return notices


def _dedupe(warnings: list[Notice]) -> list[Notice]:
    return list(dict.fromkeys(warnings))
