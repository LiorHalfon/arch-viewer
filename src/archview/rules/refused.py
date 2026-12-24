"""The rules a check refuses because they could never fire on this project.

Each is a `ConfigError` that says where the rule belongs, or what to write instead: a rule
that looks like protection and is none is worse than no rule. What can be told from the
rules file alone is refused as it is read (`rules_file.py`).
"""

from __future__ import annotations

from archview.model.graph import Model
from archview.model.index import index_of
from archview.rules.components import ComponentMap
from archview.rules.config import (
    Config,
    ConfigError,
    Forbidden,
    grants,
    reject_stdlib,
    stdlib_names,
)
from archview.rules.edges import component_map
from archview.rules.qualified import Names, owner


def refuse_names(whole: Model, model: Model, config: Config, components: ComponentMap) -> None:
    """Refuse a rule on a name that no import can have at that end."""
    _reject_stdlib_targets(whole, model, config, components)
    _reject_outside_sources(model, config)


def refuse_parts(whole: Model, config: Config, names: Names) -> None:
    """Refuse a rule on the inside of one component, which rules do not see."""
    _reject_part_keys(config, names)
    _reject_one_component(whole, config, names)
    _reject_own_parts(config, names)


def _reject_stdlib_targets(
    whole: Model, model: Model, config: Config, components: ComponentMap
) -> None:
    """The extractor drops stdlib imports, so a `to` that names a stdlib module would never
    fire, unless the project has a component of that name (ADR 0011)."""
    stdlib = stdlib_names(config.language, config.tsconfig)
    if not stdlib:
        return
    own = _own_names(whole, model, config, components)
    prefix = f"{config.path}: " if config.scope else ""
    for f in config.forbidden:
        if f.target not in own and owner(f.target) not in own:
            reject_stdlib(f.target, stdlib, f"{config.table}.forbidden", prefix)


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
