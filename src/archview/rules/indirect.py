"""The `forbidden` rules with `indirect = true`: no chain of imports may lead from one end
to the other, through whatever code (ADR 0035).
"""

from __future__ import annotations

from archview.model.chains import Chain, Place, on_the_way, runtime_first
from archview.model.graph import Import, Model, Pair
from archview.model.index import index_of
from archview.rules.components import ComponentMap
from archview.rules.config import ALL_COMPONENTS, Config, Forbidden
from archview.rules.edges import exemption
from archview.rules.qualified import Names, admitted
from archview.rules.report import Problem


def chain_problems(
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


def ends_of_chains(whole: Model, config: Config, components: ComponentMap) -> set[str]:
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
