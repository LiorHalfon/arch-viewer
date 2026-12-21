"""Open a workspace: several packages, each with its own project, joined by name.

A cross-package import already shows up as an outside edge in each package's own
model (ADR 0011's outside edges). This module does the one new thing workspace mode needs:
attribute an outside name to the sibling package it belongs to, so a later checker or
view can treat it as a workspace edge rather than an ordinary third-party one.

The structure is a federation, not a merged model: each package keeps its own
`Project`, language and separator. Merging would collide Python's `.` ids with
TypeScript's `/` ids, since `Model` carries a single `project` string and a single
`separator` (see ADR 0012).
"""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Collection, Iterable, Iterator
from dataclasses import dataclass, replace
from pathlib import Path

from archview.extract.siblings import resolve_targets
from archview.model.cycles import components, find_cycles
from archview.model.flow import find_flow
from archview.model.graph import ExtractionWarning, Import, Model, Pair
from archview.model.layers import assign_layers
from archview.model.metrics import DEFAULT_THRESHOLD
from archview.model.query import Cycle, cycles_among
from archview.model.view import View, ViewEdge, ViewNode
from archview.project import Project, open_project, package_dir, project_report, rules_files
from archview.rules.baseline import Baseline, apply_baseline, baseline_of, load_baseline
from archview.rules.config import (
    ALL_COMPONENTS,
    Config,
    ConfigError,
    Forbidden,
    WorkspaceRules,
    grants,
)
from archview.rules.edges import Edges, checked_imports, component_edges, component_map, exemption
from archview.rules.notices import no_change_reason, unchecked
from archview.rules.problems import (
    cycle_problems,
    forbidden_problem,
    not_allowed_part,
    rule_problems,
)
from archview.rules.qualified import (
    SEP,
    admitted,
    is_qualified,
    narrowing,
    owner,
    whole,
    widened,
)
from archview.rules.report import Notice, Problem, Report, WorkspaceReport
from archview.rules.rules_file import RULES_FILE, config_at, find_config, read_toml
from archview.rules.why import explained


@dataclass(frozen=True, slots=True)
class Package:
    """One workspace member: its own project, plus how siblings may refer to it."""

    name: str
    path: Path
    aliases: frozenset[str]
    project: Project
    has_rules: bool


@dataclass(frozen=True, slots=True)
class Workspace:
    name: str
    root: Path
    packages: tuple[Package, ...]
    config: Config

    @property
    def rules(self) -> WorkspaceRules:
        """The `[archview.workspace]` table: `open_workspace` refuses a config without one."""
        if self.config.workspace is None:
            raise ConfigError(f"no [{self.config.table}.workspace] table for workspace {self.name}")
        return self.config.workspace


def open_workspace(
    root: Path, config_path: Path | None = None, config: Config | None = None
) -> Workspace:
    """Open every package the `[archview.workspace]` table at `root` lists. `config`,
    when given, is already parsed - a caller that had to load it anyway (`cli._workspace_root`)
    passes it through rather than having this function parse the rules file again."""
    root = Path(root).expanduser().resolve()
    path = config_path or find_config(root)
    if config is None:
        config = config_at(path)
    if config.workspace is None:
        raise ConfigError(f"no [{config.table}.workspace] table in {path or root / RULES_FILE}")
    # Guards a synthetic `config` passed in with a workspace table but no file behind
    # it (e.g. built in a test): there is no raw TOML to re-read an inert key from, so
    # the check below cannot run.
    if path is not None:
        _reject_inert_root_keys(config, path)
    base = path.parent if path else root
    packages = _open_packages(config.workspace.packages, base)
    return Workspace(config.package or root.name, root, packages, config)


# Keys `Config` happily parses at a workspace root's bare `[archview]` table but never
# consults there: each member is checked with its own `Config` (`type_checking_imports`,
# issue #8), and `between` is checked with a `Config` `_between_config` builds fresh,
# which does not carry `externals_undeclared` either (review). Both used to read as
# applied when they were not.
_INERT_ROOT_KEYS = frozenset({"type_checking_imports", "externals_undeclared"})


def _reject_inert_root_keys(config: Config, path: Path) -> None:
    """A key in `_INERT_ROOT_KEYS`, set at a workspace root, can never take effect
    there. Detecting this needs the raw table, not the parsed `Config`: a key's own
    default (`type_checking_imports`'s "include", `externals_undeclared`'s "allow")
    does not tell a set value apart from an unset one.
    """
    present = sorted(_INERT_ROOT_KEYS & _root_table(path, config.table).keys())
    if present:
        key = present[0]
        raise ConfigError(
            f"[{config.table}] {key} has no effect at a workspace root - each "
            "package is checked with its own config. Set it in the package's own "
            "rules file instead."
        )


def _root_table(path: Path, table: str) -> dict:
    """The raw table `table` names (e.g. "archview" or "tool.archview") in `path`,
    parsed but not validated - so a rejected key can still be seen before `Config`
    would ever carry it."""
    data = read_toml(path)
    for key in table.split("."):
        value = data.get(key)
        if not isinstance(value, dict):
            return {}
        data = value
    return data


def _open_packages(entries: tuple[str, ...], base: Path) -> tuple[Package, ...]:
    """Open each listed package path, sorted by name; reject a name collision."""
    by_name: dict[str, Package] = {}
    for entry in entries:
        package = _open_package(base / entry)
        clash = by_name.get(package.name)
        if clash is not None:
            raise ConfigError(
                f"two workspace packages are both named {package.name!r}: "
                f"{clash.path} and {package.path}"
            )
        by_name[package.name] = package
    return tuple(sorted(by_name.values(), key=lambda p: p.name))


def _open_package(path: Path) -> Package:
    project = open_project(path)
    return Package(
        name=project.package,
        path=project.repo,
        aliases=aliases(project),
        project=project,
        has_rules=project.config_path is not None,
    )


def aliases(project: Project) -> frozenset[str]:
    """How siblings may refer to `project`: its top-level name, plus, for
    TypeScript, the name(s) its `package.json` gives it."""
    names = {project.package}
    if project.model.language == "typescript":
        names |= _npm_names(project.repo)
    return frozenset(names)


def _npm_names(repo: Path) -> set[str]:
    """The `package.json` `name`, with and without an `@scope/` prefix; a missing
    or malformed file is ignored rather than failing the run."""
    try:
        data = json.loads((repo / "package.json").read_text())
    except (OSError, ValueError):
        return set()
    name = data.get("name") if isinstance(data, dict) else None
    return {name, name.split("/", 1)[-1]} if isinstance(name, str) and name else set()


def _owner(outside: str, importer: Package, packages: tuple[Package, ...]) -> str | None:
    """Which sibling `outside` names, from `importer`'s point of view."""
    if outside.startswith("../"):
        return _owner_by_path(outside, importer, packages)
    return next(
        (p.name for p in sorted(packages, key=lambda p: p.name) if outside in p.aliases), None
    )


def _owner_by_path(outside: str, importer: Package, packages: tuple[Package, ...]) -> str | None:
    """A `../`-relative resolution belongs to whichever package's directory contains it."""
    target = (importer.path / outside).resolve()
    return next(
        (p.name for p in sorted(packages, key=lambda p: p.name) if target.is_relative_to(p.path)),
        None,
    )


@dataclass(frozen=True, slots=True)
class CrossEdges:
    """One pass over the workspace, three views of the same imports.

    `by_package` is what ADR 0012 checks: (source package, target package). `by_component`
    narrows the target to the component actually reached - (source package,
    "target.component") - which is what a public surface is checked against (issue #4).
    The component is joined to its package with a dot in both languages, as rules
    write it (`core.ports`, `core.index.ts`).
    `unplaced` holds the imports whose component could not be determined; they are still
    checked at package level and reported, never silently passed.
    """

    by_package: dict[Pair, list[Import]]
    by_component: dict[Pair, list[Import]]
    unplaced: tuple[Import, ...]


def cross_edges(ws: Workspace) -> CrossEdges:
    """Every package's outside edges (ADR 0011) whose target is a sibling, attributed.

    A workspace exception exempts a cross-package import the same way a package's own
    `[archview.exceptions]` exempt an internal one - `exemption` is the same helper.
    """
    targets = resolve_targets(_python_roots(ws))
    by_package: dict[Pair, list[Import]] = defaultdict(list)
    by_component: dict[Pair, list[Import]] = defaultdict(list)
    unplaced: list[Import] = []
    for package, sibling, imp in _crossing(ws):
        by_package[(package.name, sibling)].append(imp)
        component = _component_of(imp, package, sibling, ws, targets)
        if component is None:
            unplaced.append(imp)
        else:
            by_component[(package.name, component)].append(imp)
    return CrossEdges(
        _sorted_edges(by_package),
        _sorted_edges(by_component),
        tuple(sorted(unplaced, key=lambda i: (i.file, i.line))),
    )


def _crossing(ws: Workspace) -> Iterator[tuple[Package, str, Import]]:
    """Each import from one package into another that no exception exempts, between the
    package that makes it and the name of the sibling it reaches."""
    exceptions = ws.rules.exceptions
    for package in ws.packages:
        sep = package.project.model.separator
        for outside, imports in _outside_imports(package).items():
            sibling = _owner(outside, package, ws.packages)
            if sibling not in (None, package.name):
                kept = (imp for imp in imports if exemption(imp, exceptions, sep) is None)
                yield from ((package, sibling, imp) for imp in kept)


def _sorted_edges(edges: dict[Pair, list[Import]]) -> dict[Pair, list[Import]]:
    return {
        pair: sorted(imps, key=lambda i: (i.file, i.line)) for pair, imps in sorted(edges.items())
    }


def _python_roots(ws: Workspace) -> dict[str, Path]:
    """The source roots of the workspace's Python packages, for `resolve_targets`."""
    return {
        p.name: p.project.source_root for p in ws.packages if p.project.model.language == "python"
    }


def _component_of(
    imp: Import,
    importer: Package,
    sibling: str,
    ws: Workspace,
    targets: dict[tuple[str, int], str],
) -> str | None:
    """`sibling.component` for the part of `sibling` this import reaches, or None.

    Python comes from the workspace resolution pass, the only thing that can see past
    grimp's squashing. TypeScript carries `Import.resolved`, the path tsc resolved
    before the extractor squashed the target to a package name - so every TypeScript
    form that tsc can resolve places, and one it cannot is reported rather than
    guessed at (ADR 0013).
    """
    module = targets.get((imp.importer, imp.line))
    if module is not None:
        return _qualified(module, sibling, ".")
    if imp.resolved is not None:
        return _qualified_by_path(imp.resolved, importer, sibling, ws)
    return None


def _qualified(module: str, sibling: str, sep: str) -> str:
    """`core.model.Thing` -> `core.model`, `core/ports/p.ts` -> `core.ports`: the
    component reached, joined to its package with a dot as rules write it. The package
    root itself -> `core`."""
    rest = module[len(sibling) :].lstrip(sep)
    return f"{sibling}{SEP}{rest.split(sep)[0]}" if rest else sibling


def _qualified_by_path(resolved: str, importer: Package, sibling: str, ws: Workspace) -> str | None:
    """`resolved` is a path relative to the *importing* package's repo.

    The component comes from the owner's own model rather than from path arithmetic:
    a TypeScript node id drops the source root (`src/index.ts` -> `core/index.ts`), so
    only the extractor that built the ids can map a file back to one.
    """
    owner = _package_by_name(ws, sibling)
    try:
        inside = (importer.path / resolved).resolve().relative_to(owner.path.resolve())
    except ValueError:
        return None
    wanted = inside.as_posix()
    node = next((n for n in owner.project.model.nodes if n.file == wanted), None)
    if node is None:
        return None
    return _qualified(node.id, sibling, owner.project.model.separator)


def _package_by_name(ws: Workspace, name: str) -> Package:
    return next(p for p in ws.packages if p.name == name)


def _outside_imports(package: Package) -> dict[str, list[Import]]:
    """A package's own outside edges, keyed by the outside name alone.

    `checked_imports` drops TYPE_CHECKING-only imports first, exactly as `check()`
    does for a package's own rules (A4): a workspace must not fire on the same
    pattern that is silently ignored inside a single package by default.

    The package's own `[[archview.exceptions]]` are stripped before `component_edges`
    sees them: ADR 0011 widened exceptions to exempt outside edges too, so a package's own
    exception would otherwise exempt a cross-package import before `cross_edges` ever
    saw it - the root rules file, via `[[archview.workspace.exceptions]]`, is the only
    authority for what crosses a package line. The package's own `check()` still
    applies its own exceptions to its own `[archview.externals]` rules; only this
    workspace-attribution pass ignores them.
    """
    project = package.project
    model = checked_imports(project.model, project.config)
    components = component_map(project.config, model)
    edges = component_edges(model, components, replace(project.config, exceptions=()))
    by_outside: dict[str, list[Import]] = defaultdict(list)
    for (_, outside), imports in edges.outside.items():
        by_outside[outside] += imports
    return by_outside


def check_workspace(ws: Workspace) -> WorkspaceReport:
    """Each package's own check, where it has rules, plus the rules between them.
    `between` speaks for a package without rules: each nested rules file it has, and each
    file that could not be read."""
    packages = tuple(
        (p.name, project_report(p.project, in_workspace=True)) for p in ws.packages if p.has_rules
    )
    between = _check_between(ws)
    unread = unread_files(ws, [p for p in ws.packages if not p.has_rules])
    warnings = (*between.warnings, *_unchecked_member_rules(ws), *map(unchecked, unread))
    return WorkspaceReport(ws.name, packages, replace(between, warnings=warnings))


def unread_files(
    ws: Workspace, packages: Iterable[Package] | None = None
) -> tuple[ExtractionWarning, ...]:
    """`Model.unread` of these packages, or of all, each file as seen from the workspace root."""
    return tuple(
        replace(w, file=_shown(ws, p.project.repo / w.file))
        for p in (ws.packages if packages is None else packages)
        for w in p.project.model.unread
    )


def _unchecked_member_rules(ws: Workspace) -> list[Notice]:
    """Nested rules files in a package without a rules file of its own: nothing checks
    inside that package, so each file is named rather than passed over unread."""
    unread = [p for p in ws.packages if not p.has_rules]
    found = sorted(
        (_shown(ws, path), p.name) for p in unread for path in rules_files(package_dir(p.project))
    )
    return [
        Notice(
            "unchecked_rules_file", f"{shown} is not checked: {name} has no rules file of its own"
        )
        for shown, name in found
    ]


def _shown(ws: Workspace, path: Path) -> str:
    """`path` relative to the workspace root with POSIX separators, or in full outside it."""
    path = path.resolve()
    return path.relative_to(ws.root).as_posix() if path.is_relative_to(ws.root) else str(path)


def between_baseline(ws: Workspace) -> Baseline:
    """What `--update-baseline` writes for the rules between packages: their check
    without the workspace baseline. No package's own check runs, so a package baseline
    that `--update-baseline` has yet to write is no obstacle."""
    rules = ws.rules
    cleared = replace(ws, config=replace(ws.config, workspace=replace(rules, baseline=None)))
    return baseline_of(_check_between(cleared))


def _check_between(ws: Workspace) -> Report:
    rules = ws.rules
    present = tuple(p.name for p in ws.packages)
    cross = cross_edges(ws)
    _place_names(ws, rules)
    _reject_one_package(ws, rules)
    _reject_unpublished_grants(ws, rules)
    config = _between_config(ws.config, rules)
    parts = tuple(f for f in rules.forbidden if _names_a_part(f, present))
    banned, caught = _part_forbidden(cross, ws, parts, config)
    plain = replace(config, forbidden=tuple(f for f in rules.forbidden if f not in parts))
    edges = Edges(internal=_without(cross.by_package, caught), outside={}, exceptions_used=set())
    problems = explained(
        [
            *banned,
            *rule_problems(edges, present, _package_level(plain, rules)),
            *cycle_problems(cross.by_package, present, config),
            *_component_problems(_without(cross.by_component, caught), ws, rules, config),
        ],
        rules.change_reason,
        whole=present,
    )
    ordered = tuple(sorted(problems, key=lambda p: (p.components, p.kind)))
    warnings = (
        *_unplaced_warnings(cross, ws),
        *_no_package_warnings(rules, present, config),
        *_change_reason_warnings(ws, rules, present, config),
    )
    report = Report(ws.name, present, ordered, warnings)
    if rules.baseline:
        report = _apply_workspace_baseline(report, ws.root, rules.baseline)
    return report


def _unplaced_warnings(cross: CrossEdges, ws: Workspace) -> tuple[Notice, ...]:
    """An import we could not attribute to a component is named, never passed over.

    It still counts at package level; what is missing is only the public-surface
    check, and silently skipping that is exactly the "looks protected but is not"
    failure this tool exists to prevent.
    """
    owner = {imp: name for (_, name), imps in cross.by_package.items() for imp in imps}
    return tuple(
        Notice(
            "unplaced_import",
            f"{imp.file}:{imp.line} {imp.text.strip()}: could not tell which component of "
            f"{owner.get(imp, 'the sibling')} this reaches, so its public surface was not checked",
        )
        for imp in sorted(cross.unplaced, key=lambda i: (i.file, i.line))
    )


def _names_a_part(f: Forbidden, packages: tuple[str, ...]) -> bool:
    return is_qualified(f.source, packages) or is_qualified(f.target, packages)


def _part_forbidden(
    cross: CrossEdges, ws: Workspace, rules: tuple[Forbidden, ...], config: Config
) -> tuple[list[Problem], set[Import]]:
    """The problems from `forbidden` rules that name a part of a package (issue #19),
    and the imports they caught. `from` is matched against the component of the
    importing module, `to` against the component the import reaches; an import whose
    component could not be placed cannot break a qualified `to`, and is already
    reported as unplaced. Each import goes to the first rule it breaks."""
    reached = {imp: target for (_, target), imps in cross.by_component.items() for imp in imps}
    problems: list[Problem] = []
    caught: set[Import] = set()
    rule_name = f"{config.table}.forbidden"
    for rule in rules:
        hits = _caught_by(rule, _without(cross.by_package, caught), reached, ws)
        for (source, target), imports in sorted(hits.items()):
            problems.append(
                forbidden_problem(source, target, imports, rule_name, config.fail_on_violations)
            )
            caught.update(imports)
    return problems, caught


def _caught_by(
    rule: Forbidden, by_package: dict[Pair, list[Import]], reached: dict[Import, str], ws: Workspace
) -> dict[Pair, list[Import]]:
    """The imports that break `rule`, by the two ends as a problem names them."""
    hits: dict[Pair, list[Import]] = defaultdict(list)
    for (source, package), imports in by_package.items():
        sep = _package_by_name(ws, source).project.model.separator
        for imp in imports:
            if _matches(rule.source, source, _qualified(imp.importer, source, sep)) and (
                _matches(rule.target, package, reached.get(imp))
            ):
                hits[(_side(rule.source, source), _side(rule.target, package))].append(imp)
    return hits


def _matches(name: str, package: str, part: str | None) -> bool:
    """True if a rule's `name` covers `part` of `package`: `*`, the package itself, or,
    for a qualified name, the component it names."""
    if name == ALL_COMPONENTS:
        return True
    if is_qualified(name):
        return part is not None and admitted(part, (name,))
    return name == package


def _side(name: str, package: str) -> str:
    """How a problem names one side of a rule: the part when the rule names one."""
    return name if is_qualified(name) else package


def _without(edges: dict[Pair, list[Import]], caught: set[Import]) -> dict[Pair, list[Import]]:
    kept = {pair: [i for i in imports if i not in caught] for pair, imports in edges.items()}
    return {pair: imports for pair, imports in kept.items() if imports}


def _components(package: Package) -> tuple[str, ...]:
    """The components a workspace can name in `package`: the children of its root."""
    model = package.project.model
    cut = len(model.project) + len(model.separator)
    return tuple(sorted(n.id[cut:] for n in model.nodes if n.parent == model.project))


def _names_used(rules: WorkspaceRules, table: str) -> Iterator[tuple[str, str]]:
    """(key, name) for every name in an `allowed` value or a `forbidden` rule."""
    for source, targets in grants(rules.allowed):
        yield from ((f"[{table}.allowed.{source}]", name) for name in targets)
    for f in rules.forbidden:
        yield f"[[{table}.forbidden]] from", f.source
        yield f"[[{table}.forbidden]] to", f.target


def _prefix(ws: Workspace) -> str:
    """The rules file, as the start of a message about what is in it."""
    return f"{ws.config.path}: " if ws.config.path else ""


def _place_names(ws: Workspace, rules: WorkspaceRules) -> None:
    """Every qualified name in the workspace's `allowed` values and `forbidden` rules
    must name a package and one of its components; otherwise it is a `ConfigError`,
    as ADR 0018 made it in a single package. A rule that names nothing archview can
    place would never fire (issue #19)."""
    packages = {p.name: p for p in ws.packages}
    for where, name in _names_used(rules, f"{ws.config.table}.workspace"):
        if is_qualified(name, packages):
            _place(name, f"{_prefix(ws)}{where} names {name!r}", packages)


def _place(name: str, said: str, packages: dict[str, Package]) -> None:
    package, component = name.split(SEP, 1)
    if package not in packages:
        known = ", ".join(sorted(packages))
        raise ConfigError(
            f"{said}, but {package!r} is not a package of the workspace ({known}); a "
            "qualified name is a package, a dot, and one of its components"
        )
    components = _components(packages[package])
    if component not in components:
        raise ConfigError(
            f"{said}, but {package} has no component {component!r}; it has: "
            f"{', '.join(components) or 'none'}"
        )


def _reject_one_package(ws: Workspace, rules: WorkspaceRules) -> None:
    """The rules between packages see no import inside one, so a `forbidden` rule with
    both ends in the same package, or a package granted a part of itself, would do
    nothing (ADR 0037)."""
    packages = {p.name for p in ws.packages}
    table = f"{ws.config.table}.workspace"
    for f in rules.forbidden:
        package = whole(f.source, packages)
        if package in packages and package == whole(f.target, packages):
            raise ConfigError(
                f"{_prefix(ws)}[[{table}.forbidden]] from = {f.source!r}, to = {f.target!r}: both "
                f"ends are in {package}, and a rule here checks the imports between packages. "
                f"Put it in {package}'s own rules file"
            )
    for package, name in _granted_parts(rules, packages):
        if owner(name) == package:
            raise ConfigError(
                f"{_prefix(ws)}[{table}.allowed.{package}] names {name!r}, a part of {package} "
                "itself, and a rule here checks the imports between packages. Say what "
                f"{package}'s components may import in {package}'s own rules file"
            )


def _granted_parts(
    rules: WorkspaceRules, packages: Collection[str] = ()
) -> Iterator[tuple[str, str]]:
    """(package, part) for every grant that names a part of a package."""
    for source, targets in grants(rules.allowed):
        yield from ((source, name) for name in targets if is_qualified(name, packages))


def _no_package_warnings(
    rules: WorkspaceRules, packages: tuple[str, ...], config: Config
) -> list[Notice]:
    """A plain `forbidden` name that is no package can never fire between packages."""
    return [
        Notice(
            "unknown_component",
            f"[[{config.table}.forbidden]] {side} names {name!r}, which is not a package of "
            "the workspace; the rules between packages see only imports between them",
        )
        for f in rules.forbidden
        for side, name in (("from", f.source), ("to", f.target))
        if name != ALL_COMPONENTS and name not in packages and not is_qualified(name, packages)
    ]


def _change_reason_warnings(
    ws: Workspace, rules: WorkspaceRules, packages: tuple[str, ...], config: Config
) -> list[Notice]:
    """A `[workspace.change_reason]` key that names no package, and no component of one,
    explains nothing; once the table is there, the packages it leaves out are named
    (ADR 0031)."""
    warnings = [
        Notice(
            "unknown_component",
            f"[{config.table}.change_reason] names {name!r}, which is no package of the "
            "workspace or component of one",
        )
        for name in sorted(rules.change_reason)
        if not _names_package_or_component(ws, name, packages)
    ]
    missing = [p for p in sorted(packages) if p not in rules.change_reason]
    if rules.change_reason and missing:
        warnings.append(no_change_reason(missing, len(packages), "package"))
    return warnings


def _names_package_or_component(ws: Workspace, name: str, packages: tuple[str, ...]) -> bool:
    if name in packages:
        return True
    package, _, component = name.partition(SEP)
    by_name = {p.name: p for p in ws.packages}
    return package in by_name and component in _components(by_name[package])


def _package_level(config: Config, rules: WorkspaceRules) -> Config:
    """The workspace `allowed` table as the package-level check sees it.

    A qualified grant (`core.ports`) grants the package; the narrowing it expresses is
    enforced separately by `_component_problems`. Without this the package-level check
    would deny the very import the grant exists to permit.
    """
    if not rules.allowed:
        return config
    return replace(config, allowed=widened(rules.allowed))


def _published(ws: Workspace, package: str) -> tuple[str, ...] | None:
    """The components `package` offers its siblings, or None when it publishes all."""
    owner = next((p for p in ws.packages if p.name == package), None)
    return owner.project.config.public if owner else None


def _reject_unpublished_grants(ws: Workspace, rules: WorkspaceRules) -> None:
    """A grant naming a component its owner does not publish can never usefully fire.

    `public` would override it, so it is a config error rather than a silent no-op -
    the reasoning ADR 0011 used for a stdlib target. A deliberate one-off belongs in
    `[[archview.workspace.exceptions]]`, which already requires a written reason.
    """
    for source, target in _granted_parts(rules):
        package = owner(target)
        published = _published(ws, package)
        if published is not None and not _is_published(target, published):
            raise ConfigError(
                f"[{ws.config.table}.workspace.allowed.{source}] names {target!r}, "
                f"which {package} does not publish. {package} publishes: "
                f"{_publishes(package, published)}"
            )


def _is_published(target: str, published: tuple[str, ...]) -> bool:
    """Whether `target`, a `package.component`, is one of the components `published` names.
    The package itself, with no component, never is."""
    return target.partition(SEP)[2] in published


def _publishes(package: str, published: tuple[str, ...]) -> str:
    return ", ".join(f"{package}{SEP}{name}" for name in published) or "nothing"


def _component_problems(
    by_component: dict[Pair, list[Import]],
    ws: Workspace,
    rules: WorkspaceRules,
    config: Config,
) -> list[Problem]:
    """An import must satisfy both the owner's `public` and any qualified grant."""
    allowed = rules.allowed or {}
    problems = []
    for (source, target), imports in by_component.items():
        package = owner(target)
        published = _published(ws, package)
        if published is not None and not _is_published(target, published):
            table = _package_by_name(ws, package).project.config.table
            problems.append(_private(source, target, imports, published, table, config))
            continue
        parts = narrowing(allowed.get(source), package)
        if parts and not admitted(target, parts):
            problems.append(not_allowed_part(source, target, imports, parts, config))
    return problems


def _private(
    source: str,
    target: str,
    imports: list[Import],
    published: tuple[str, ...],
    owner_table: str,
    config: Config,
) -> Problem:
    package = owner(target)
    return Problem(
        kind="private",
        rule=f"{owner_table}.public",
        components=(source, target),
        count=len(imports),
        imports=tuple(imports),
        hint=(
            f"{target} is not part of {package}'s public surface. {package} publishes: "
            f"{_publishes(package, published)}. Import one of those, or ask {package}'s "
            "owner to publish it."
        ),
        fails=config.fail_on_violations,
    )


def _between_config(root: Config, rules: WorkspaceRules) -> Config:
    """A `Config` carrying just what `rule_problems`/`cycle_problems` need. `table`
    derives from the root rules file's own table, exactly as every other rule name
    does, so a `pyproject.toml`-based workspace ("tool.archview") does not report
    problems against "archview.workspace", an identifier that does not exist there."""
    return Config(
        table=f"{root.table}.workspace",
        allowed=rules.allowed,
        forbidden=rules.forbidden,
        fail_on_violations=rules.fail_on_violations,
        fail_on_cycles=rules.fail_on_cycles,
        change_reason=rules.change_reason,
    )


def _apply_workspace_baseline(report: Report, root: Path, name: str) -> Report:
    path = root / name
    if not path.is_file():
        raise ConfigError(f"baseline {path} does not exist; `archview check --update-baseline`")
    return apply_baseline(report, load_baseline(path), path.name)


def workspace_view(ws: Workspace, threshold: float = DEFAULT_THRESHOLD) -> View:
    """The workspace's top level: each package a node, cross-package imports the
    edges between them. Mirrors `build_view`'s shape, and returns the same `View`, so
    `to_dot`, `to_mermaid`, `view_to_dict` and the violations overlay work on it
    unchanged.

    A package's abstractness and zone are not computed across packages - aggregating
    Martin metrics across languages is out of scope - so every node keeps `zone`
    "isolated" and the metric fields at their defaults, exactly as an external node
    does today. `threshold` is accepted only for signature parity with `build_view`;
    it plays no part here.

    The cycles and the order are worked out between packages, so a line to a published
    component is marked as the line between the two packages is.
    """
    by_name = {p.name: p for p in ws.packages}
    children = frozenset(by_name)
    cross = cross_edges(ws)
    grouped = cross.by_package

    component = components(children, grouped)
    cycles = find_cycles(children, grouped)
    cyclic = {name for cycle in cycles for name in cycle}
    flow = find_flow(children, grouped)
    layer = assign_layers(children, grouped.keys() - flow.against)

    nodes = [
        _package_node(by_name[name], grouped, layer[name], name in cyclic)
        for name in sorted(children)
    ]
    nodes += _public_nodes(ws, layer)
    edges = tuple(
        ViewEdge(
            source=s,
            target=t,
            count=len(imports),
            in_cycle=component[s] == component[package],
            imports=tuple(imports),
            type_checking=all(i.type_checking for i in imports),
            against=(s, package) in flow.against,
            main=(s, package) in flow.main,
        )
        for (s, t), package, imports in _drawn_edges(cross, ws)
    )
    return View(root=ws.name, nodes=tuple(nodes), edges=edges, cycles=cycles)


def _public_nodes(ws: Workspace, layer: dict[str, int]) -> list[ViewNode]:
    """One box per published component, drawn inside its package's box.

    A package that declares no `public` list draws exactly as it did before: one node,
    no children. Chosen over a label on the node because a legal dependency then
    visibly terminates at a port and a violation visibly bypasses one (ADR 0013).
    """
    found = []
    for package in ws.packages:
        published = package.project.config.public
        if published is None:
            continue
        sep = package.project.model.separator
        for name in sorted(published):
            found.append(
                ViewNode(
                    id=f"{package.name}{sep}{name}",
                    name=name,
                    kind="package",
                    module_count=0,
                    layer=layer.get(package.name, 0),
                    in_cycle=False,
                    fan_in=0,
                    fan_out=0,
                    parent=package.name,
                )
            )
    return found


def _drawn_edges(cross: CrossEdges, ws: Workspace) -> list[tuple[Pair, str, list[Import]]]:
    """Cross-package edges, landing on a published component where there is one: the two
    boxes each one connects, the package it lands in, and its imports.

    An import that reaches a private component keeps the package as its target, so it
    is drawn going past the ports rather than through one.
    """
    component_of = {imp: target for (_, target), imps in cross.by_component.items() for imp in imps}
    drawn: dict[Pair, list[Import]] = defaultdict(list)
    lands_in: dict[str, str] = {}
    for (source, name), imports in cross.by_package.items():
        package = _package_by_name(ws, name)
        for imp in imports:
            landing = _landing(package, component_of.get(imp, ""))
            drawn[(source, landing)].append(imp)
            lands_in[landing] = name
    return [(pair, lands_in[pair[1]], imps) for pair, imps in _sorted_edges(drawn).items()]


def _landing(package: Package, target: str) -> str:
    """The id of the box a line to `target` ends at: the published component, or else the
    package."""
    if not _is_published(target, package.project.config.public or ()):
        return package.name
    return f"{package.name}{package.project.model.separator}{target.partition(SEP)[2]}"


def _package_node(
    package: Package, grouped: dict[Pair, list[Import]], layer: int, in_cycle: bool
) -> ViewNode:
    incoming = [i for (_, t), imps in grouped.items() if t == package.name for i in imps]
    outgoing = [i for (s, t), imps in grouped.items() if s == package.name for i in imps]
    return ViewNode(
        id=package.name,
        name=package.name,
        kind="package",
        module_count=_module_count(package.project.model),
        layer=layer,
        in_cycle=in_cycle,
        fan_in=len(incoming),
        fan_out=len(outgoing),
    )


def _module_count(model: Model) -> int:
    return sum(1 for n in model.nodes if n.file is not None)


def workspace_cycles(ws: Workspace) -> tuple[Cycle, ...]:
    """The cycles among the packages themselves, with a path each - the workspace's
    top-level analogue of `archview.model.query.all_cycles` for a single level.

    The path follows the lines between packages, as `workspace_view` finds its cycles,
    not the lines as drawn: one drawn to a component a package publishes is a line to
    that package (ADR 0013).
    """
    names = (p.name for p in ws.packages)
    return tuple(cycles_among(ws.name, names, cross_edges(ws).by_package))
