"""Open a repo: find its rules, its package and build the filtered model.

Shared by every face of the tool (the CLI commands and the server), so they all see
the same model for the same repo. `project_report` also checks each nested rules file
found below the package directory (ADR 0016), and `project_cycles` reads the levels those
files rule by their components, as the check does (issue #21).
"""

from __future__ import annotations

import os
import posixpath
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

from archview.extract import typescript
from archview.extract.discover import find_named, find_packages, has_init, top_package
from archview.extract.errors import ExtractionError
from archview.extract.python import build_model
from archview.model.filter import scoped_model, without_files
from archview.model.graph import Import, Model
from archview.model.index import index_of
from archview.model.names import stripped_source_root, within
from archview.model.query import Cycle, all_cycles, cycles_among
from archview.rules.baseline import (
    BASELINE_FILE,
    Baseline,
    apply_baseline,
    baseline_of,
    load_baseline,
)
from archview.rules.check import check
from archview.rules.config import Config, ConfigError
from archview.rules.edges import component_edges, component_map, present_components
from archview.rules.report import Notice, Report
from archview.rules.rules_file import (
    RULES_FILE,
    config_at,
    find_config,
    load_config,
    load_nested_config,
)
from archview.rules.scopes import check_scope


class ProjectError(Exception):
    """The repo cannot be analysed as asked."""


class SeveralPackages(ProjectError):
    """More than one top-level Python package, and none was named."""


@dataclass(frozen=True, slots=True)
class Project:
    repo: Path
    package: str
    source_root: Path
    config: Config
    config_path: Path | None
    model: Model
    opened: str | None = None  # the package inside `package` that the path is (ADR 0034)
    planned: frozenset[Import] = frozenset()  # the imports in `model` that a plan added


@dataclass(frozen=True, slots=True)
class Location:
    """The project a path stands for. For a package's folder, or one inside it, that is
    the folder the package is imported from, the package's name, and in `folder` the id of
    the folder itself (ADR 0034)."""

    repo: Path
    package: str | None = None
    language: str | None = None
    folder: str | None = None


@dataclass(frozen=True, slots=True)
class Scope:
    """A package whose own rules file holds the rules between its children."""

    id: str
    rules: Path
    shown: str  # how reports name `rules`: relative to the repo, POSIX separators
    config: Config


def locate(
    path: Path,
    package: str | None = None,
    config_path: Path | None = None,
    config: Config | None = None,
    language: str | None = None,
    tsconfig: str | None = None,
) -> Location:
    """The project `path` stands for: `path` itself, unless it is a Python package's folder."""
    here = Path(path).expanduser().resolve()
    if not here.is_dir():
        raise ProjectError(f"{here} is not a directory")
    own = find_config(here)
    if config is None:
        config = config_at(config_path or own)
    top = top_package(here)
    if (
        top is None
        or _language(here, config, language, tsconfig) == "typescript"
        or _holds_the_project(here, top, package or config.package, own)
    ):
        return Location(here, package, language)
    return _inside(top, here)


def _inside(top: Path, here: Path) -> Location:
    """The project that holds the package `top`, opened at `here` in it."""
    root = top.parent
    repo = root.parent if root.name == "src" else root
    return Location(repo, top.name, "python", ".".join(here.relative_to(root).parts))


def _holds_the_project(here: Path, top: Path, asked: str | None, rules: Path | None) -> bool:
    """Whether the folder `here`, in the package `top`, is a repo all the same: its own
    `rules`, or --package, name a package it holds."""
    return asked not in (None, top.name) or (rules is not None and here == top)


def open_project(
    repo: Path,
    package: str | None = None,
    config_path: Path | None = None,
    config: Config | None = None,
    language: str | None = None,
    tsconfig: str | None = None,
) -> Project:
    """Analyse `repo` with the rules at `config_path`, found in the repo, or given as `config`.

    A package's own folder, or one inside it, opens the project that holds the package."""
    at = locate(repo, package, config_path, config, language, tsconfig)
    path = config_path or find_config(at.repo)
    if at.folder and path and path == neighbours_rules(at):
        path = None
    if config is None:
        config = config_at(path)
    tsconfig = tsconfig or config.tsconfig
    if _language(at.repo, config, at.language, tsconfig) == "typescript":
        return _open_typescript(at, config, path, tsconfig)
    return _open_python(at, config, path)


def _open_typescript(
    at: Location, config: Config, path: Path | None, tsconfig: str | None
) -> Project:
    model = _typescript_model(at.repo, config, at.package or config.package, tsconfig)
    kept = without_files(model, config.exclude)
    return Project(at.repo, model.project, at.repo, config, path, kept)


def _open_python(at: Location, config: Config, path: Path | None) -> Project:
    name, packages = _python_packages(at, config)
    extra = (
        tuple(sorted((n, root) for n, root in packages.items() if n != name))
        if config.source_roots
        else ()
    )
    try:
        model = build_model(name, packages[name], relative_to=at.repo, extra=extra)
    except ExtractionError as error:
        raise ProjectError(str(error)) from None
    model = without_files(model, config.exclude)
    inside = at.folder != name and at.folder in index_of(model).nodes
    opened = at.folder if inside else None
    return Project(at.repo, name, packages[name], config, path, model, opened)


def neighbours_rules(at: Location) -> Path | None:
    """The rules file in `at.repo` when it rules another package than `at.package`: the
    `archview.toml` beside `tests/` is about the code it tests."""
    path = find_config(at.repo)
    if path is None or at.package is None:
        return None
    config = load_config(path)
    if (
        config.workspace is None
        and _language(at.repo, config, None, config.tsconfig) == "python"
        and config.package in (None, at.package)
        and at.package in _packages(at.repo, config)
    ):
        return None
    return path


def _language(repo: Path, config: Config, asked: str | None, tsconfig: str | None) -> str:
    """`--language`, then the rules file; else a tsconfig means TypeScript."""
    chosen = asked or config.language
    if chosen:
        return chosen
    return "typescript" if tsconfig or (repo / "tsconfig.json").is_file() else "python"


def _typescript_model(repo: Path, config: Config, name: str | None, tsconfig: str | None) -> Model:
    if len(config.source_roots) > 1:
        raise ProjectError(
            "a TypeScript project has one source root; "
            f"source_roots lists {len(config.source_roots)}"
        )
    root = config.source_roots[0] if config.source_roots else None
    try:
        return typescript.extract(repo, name, tsconfig, root)
    except typescript.ExtractionError as error:
        raise ProjectError(str(error)) from None


def _packages(repo: Path, config: Config) -> dict[str, Path]:
    if not config.source_roots:
        return find_packages(repo)
    found: dict[str, Path] = {}
    for root in config.source_roots:
        base = repo / root
        for child in sorted(base.iterdir()) if base.is_dir() else ():
            if child.is_dir() and child.name not in found and any(child.glob("*.py")):
                found[child.name] = base
    return found


def _python_packages(at: Location, config: Config) -> tuple[str, dict[str, Path]]:
    """The package to analyse, and where each package found is imported from."""
    packages = _packages(at.repo, config)
    asked = at.package or config.package
    if not config.source_roots:
        packages |= _not_searched_for(at.repo, asked, packages)
    return _choose(packages, at.repo, asked), packages


def _not_searched_for(repo: Path, asked: str | None, found: dict[str, Path]) -> dict[str, Path]:
    """A package the search skips but `asked` names; or the repo's own folder, when it is
    a package and nothing else answers."""
    if asked in found or (asked is None and found):
        return {}
    if asked and (root := find_named(repo, asked)):
        return {asked: root}
    if asked in (None, repo.name) and _is_a_package(repo):
        return {repo.name: repo.parent}
    return {}


def _is_a_package(folder: Path) -> bool:
    return has_init(folder) and "." not in folder.name  # no import can name one with a dot


def _choose(packages: dict[str, Path], repo: Path, asked: str | None) -> str:
    names = ", ".join(sorted(packages)) or "none"
    if asked is not None:
        if asked not in packages:
            raise ProjectError(f"no package {asked!r} in {repo} (found: {names})")
        return asked
    if not packages:
        raise ProjectError(
            f"no Python package (a folder with .py files) and no tsconfig.json in {repo}"
        )
    if len(packages) > 1:
        raise SeveralPackages(f"several packages in {repo} ({names}); pick one with --package")
    return next(iter(packages))


def package_dir(project: Project) -> Path:
    """The directory the model's root id stands for; nested rules files live below it."""
    if project.model.language != "typescript":
        return project.source_root / project.package
    roots = project.config.source_roots
    return project.repo / (roots[0] if roots else stripped_source_root(project.model) or "")


def scope_dir(project: Project, scope: str) -> Path:
    """The directory of the package `scope`; the inverse of `_scope_id`."""
    sep = project.model.separator
    below = scope.split(sep)[len(project.model.project.split(sep)) :]
    return package_dir(project).joinpath(*below)


def _scope_id(project: Project, below: Path) -> str:
    """The package id of a directory, given relative to the package directory."""
    return project.model.separator.join((project.model.project, *below.parts))


def nested_scopes(project: Project) -> tuple[tuple[Scope, ...], tuple[Notice, ...]]:
    """The `archview.toml` files below the package directory: the scopes they hold,
    sorted by id, and a notice for each file that is not checked."""
    base = package_dir(project)
    packages = {node.id for node in project.model.nodes if node.kind == "package"}
    scopes: list[Scope] = []
    notices: list[Notice] = []
    for path in rules_files(base):
        if path.parent == base:
            notices.extend(_not_in_use(project, path))
            continue
        scope = _scope_id(project, path.parent.relative_to(base))
        if scope in packages:
            scopes.append(_scope(project, path, scope))
        else:
            why = f"{scope} is not a package archview analyses (excluded, or not a package)"
            notices.append(_unchecked(project, path, why))
    return tuple(sorted(scopes, key=lambda s: s.id)), tuple(notices)


def _scope(project: Project, path: Path, scope: str) -> Scope:
    shown = shown_path(project, path)
    return Scope(scope, path, shown, load_nested_config(path, project.config, shown, scope))


def walk_files(root: Path, keep: Callable[[str], bool]) -> list[Path]:
    """Files below `root` whose name `keep` accepts, sorted, skipping node_modules and
    hidden directories."""
    found: list[Path] = []
    for directory, subdirs, files in os.walk(root):
        subdirs[:] = [d for d in subdirs if d != "node_modules" and not d.startswith(".")]
        found.extend(Path(directory) / name for name in files if keep(name))
    return sorted(found)


def rules_files(base: Path) -> list[Path]:
    """Every rules file below `base`."""
    return walk_files(base, lambda name: name == RULES_FILE)


def _not_in_use(project: Project, path: Path) -> list[Notice]:
    """A rules file in the package directory would hold the root's rules, which come
    from the rules file in use; say so unless it is that file."""
    rules = project.config_path or project.repo / RULES_FILE
    if path.resolve() == rules.resolve():
        return []
    why = f"the rules for {project.model.project} are read from {shown_path(project, rules)}"
    return [_unchecked(project, path, why)]


def _unchecked(project: Project, path: Path, why: str) -> Notice:
    return Notice("unchecked_rules_file", f"{shown_path(project, path)} is not checked: {why}")


def shown_path(project: Project, path: Path) -> str:
    """`path` relative to the repo with POSIX separators, or in full outside the repo."""
    path = path.resolve()
    if path.is_relative_to(project.repo):
        return path.relative_to(project.repo).as_posix()
    return str(path)


def baseline_path(project: Project) -> Path:
    """Next to the rules file unless `baseline` names another place (relative to it)."""
    base = project.config_path.parent if project.config_path else project.repo
    return base / (project.config.baseline or BASELINE_FILE)


def scope_baseline_path(scope: Scope) -> Path:
    """The same rule as `baseline_path`, with the nested rules file in place of the root's."""
    return scope.rules.parent / (scope.config.baseline or BASELINE_FILE)


def project_report(project: Project, in_workspace: bool = False) -> Report:
    """`archview check` for this project and each nested scope, each with its own
    baseline applied when there is one."""
    scopes, notices = nested_scopes(project)
    report = check(project.model, project.config, in_workspace, planned=project.planned)
    warnings = (*report.warnings, *_empty_source_root_warnings(project), *notices)
    report = replace(report, warnings=warnings)
    report = _baselined(report, baseline_path(project), project.config.baseline)
    checked = tuple((scope.shown, _scope_report(project, scope, in_workspace)) for scope in scopes)
    return replace(report, scopes=checked)


def project_cycles(
    project: Project, model: Model, root: str, fold: bool = False
) -> tuple[Cycle, ...]:
    """`all_cycles` on `model` (the project's, perhaps filtered) under `root`, except
    that a level with a rules file - the project with its rules, or a nested scope - is
    read as `check` reads it: the cycles among that file's components (issue #21)."""
    sep = model.separator
    ruled: list[tuple[str, Model, Config, str]] = []
    if project.config_path is not None and root == model.project:
        ruled.append(
            (model.project, model, project.config, shown_path(project, project.config_path))
        )
    scopes, _ = nested_scopes(project)
    ruled += [
        (scope.id, scoped_model(model, scope.id), scope.config, scope.shown)
        for scope in scopes
        if within(scope.id, root, sep)
    ]
    found = list(all_cycles(model, root, fold, skip={level for level, *_ in ruled}))
    for level, at, config, shown in ruled:
        components = component_map(config, at, fold)
        edges = component_edges(at, components).internal
        found += cycles_among(level, present_components(at, components), edges, shown)
    return tuple(sorted(found, key=lambda cycle: cycle.level))


def fresh_baselines(project: Project) -> list[tuple[Path, Baseline]]:
    """What `--update-baseline` writes: the root baseline, then one per nested scope,
    each from its own unbaselined check."""
    fresh = [(baseline_path(project), baseline_of(check(project.model, project.config)))]
    scopes, _ = nested_scopes(project)
    for scope in scopes:
        report = check_scope(project.model, scope.id, scope.config)
        fresh.append((scope_baseline_path(scope), baseline_of(report)))
    return fresh


def _scope_report(project: Project, scope: Scope, in_workspace: bool) -> Report:
    report = check_scope(
        project.model, scope.id, scope.config, in_workspace, planned=project.planned
    )
    path = scope_baseline_path(scope)
    return _baselined(report, path, scope.config.baseline, shown_path(project, path))


def _baselined(
    report: Report, path: Path, configured: str | None, shown: str | None = None
) -> Report:
    """`report` with the baseline at `path` applied; a configured baseline must exist.
    Errors name it `shown`: every scope's baseline has the same file name."""
    if path.is_file():
        return apply_baseline(report, load_baseline(path, shown), path.name)
    if configured:
        raise ConfigError(f"baseline {path} does not exist; `archview check --update-baseline`")
    return report


def _empty_source_root_warnings(project: Project) -> list[Notice]:
    """A `source_roots` entry that did not contribute to the analysed package
    (issue #10). Each language has its own truthful way to answer "did this root
    contribute anything", so this asks that language's own question rather than
    guessing from one shared rule - mirroring the existing `language`-gated seams for
    this same `source_root` discrepancy (`workspace.py`'s `p.project.model.language
    == "python"`, `server/state.py`'s branch on `"typescript"`)."""
    roots = project.config.source_roots
    if not roots:
        return []
    empty = (
        _empty_typescript_roots(project, roots)
        if project.model.language == "typescript"
        else _empty_python_roots(project, roots)
    )
    return [
        Notice(
            "empty_source_root",
            f"source root {root!r} contributed no modules to package {project.package!r}; "
            "only code under the package is analysed",
        )
        for root in empty
    ]


def _empty_python_roots(project: Project, roots: tuple[str, ...]) -> list[str]:
    """`_packages`/`_choose` pick exactly one winning root per package, and
    `project.source_root` is it - so a naive version of this would compare each
    configured root's *resolved* path against only the winner's. That over-reports:
    `source_roots = ["src", "plugins"]` with `a` under `src/` and `b` under
    `plugins/` is not a mistake - `package` exists for exactly this repo shape - so a
    root that produced a *sibling* package the current `--package` run did not select
    must not read as contributing nothing (Fix 4, review). This asks `_packages`
    again - the same question `open_project` already asked to pick a winner - for
    every root that produced *any* package, not just the chosen one, and only a root
    absent from that whole set is reported. A single configured root is never empty
    here: `_choose` raises `ProjectError` before `open_project` returns a `Project`
    unless that lone root was the one that produced the package."""
    if len(roots) <= 1:
        return []
    produced = {base.resolve() for base in _packages(project.repo, project.config).values()}
    return sorted(root for root in set(roots) if (project.repo / root).resolve() not in produced)


def _empty_typescript_roots(project: Project, roots: tuple[str, ...]) -> list[str]:
    """Unlike the Python path, `typescript.build_model`'s own root filter (`_below`)
    never validates that a configured root matched anything, so a bad single root -
    the only multiplicity TypeScript allows, `_typescript_model` rejects more than
    one - still lets `open_project` succeed, silently, with an almost-empty model.
    Ask the model directly instead: a TypeScript `Node.file` carries the configured
    root as a literal prefix by construction, so a root none of them start with
    contributed nothing - exactly what the base commit's string check got right for
    this language."""
    files = [n.file for n in project.model.nodes if n.file]
    return sorted(root for root in set(roots) if not any(_under_ts_root(f, root) for f in files))


def _under_ts_root(file: str, root: str) -> bool:
    prefix = _ts_root_prefix(root)
    return not prefix or file == prefix or file.startswith(f"{prefix}/")


def _ts_root_prefix(root: str) -> str:
    """Normalise a configured root the way `posixpath.normpath` would resolve it -
    handling `"./"`, a trailing slash and `"a/../a"` - without touching the
    filesystem: `Node.file` here is a path string from the model, not a real path
    relative to this process's cwd."""
    normalized = posixpath.normpath(root)
    return "" if normalized in (".", "") else normalized
