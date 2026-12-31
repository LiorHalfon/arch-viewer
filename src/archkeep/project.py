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

from archkeep.extract.discover import packages_in, top_package
from archkeep.extract.errors import ExtractionError, SeveralFound
from archkeep.extract.extractor import Extraction, Source
from archkeep.extract.registry import EXTRACTORS
from archkeep.model.filter import scoped_model, without_files
from archkeep.model.graph import Import, Model
from archkeep.model.index import index_of
from archkeep.model.language import DEFAULT, LANGUAGES, PYTHON, TYPESCRIPT, markers
from archkeep.model.names import stripped_source_root, within
from archkeep.model.query import Cycle, all_cycles, cycles_among
from archkeep.rules.baseline import (
    OLD_BASELINE_FILE,
    Baseline,
    apply_baseline,
    baseline_of,
    default_baseline,
    load_baseline,
)
from archkeep.rules.check import check
from archkeep.rules.config import Config, ConfigError
from archkeep.rules.edges import component_edges, component_map, present_components
from archkeep.rules.report import Notice, Report
from archkeep.rules.rules_file import (
    OLD_RULES_FILE,
    RULES_FILE,
    config_at,
    find_config,
    load_config,
    load_nested_config,
    rules_in,
)
from archkeep.rules.scopes import check_scope


class ProjectError(Exception):
    """The repo cannot be analysed as asked."""


class SeveralPackages(ProjectError):
    """More than one top-level package, and none was named."""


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
    known_as: frozenset[str] = frozenset()  # what else sibling packages may import it by
    empty_roots: tuple[str, ...] | None = None  # as the extractor gave them (ADR 0047)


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
        or _language(here, config, language, tsconfig) != PYTHON.name
        or _holds_the_project(here, top, package or config.package, own)
    ):
        return Location(here, package, language)
    return _inside(top, here)


def _inside(top: Path, here: Path) -> Location:
    """The project that holds the package `top`, opened at `here` in it."""
    root = top.parent
    repo = root.parent if root.name == "src" else root
    return Location(repo, top.name, PYTHON.name, ".".join(here.relative_to(root).parts))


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
    language = _language(at.repo, config, at.language, tsconfig)
    source = Source(at.repo, at.package or config.package, config.source_roots, tsconfig)
    return _opened(at, config, path, _read(language, source))


def _opened(at: Location, config: Config, path: Path | None, found: Extraction) -> Project:
    """The project `at`, with the rules at `path`, from what its extractor `found`."""
    model = without_files(found.model, config.exclude)
    name = model.project
    inside = at.folder != name and at.folder in index_of(model).nodes
    return Project(
        repo=at.repo,
        package=name,
        source_root=found.source_root or at.repo,
        config=config,
        config_path=path,
        model=model,
        opened=at.folder if inside else None,
        known_as=found.known_as,
        empty_roots=found.empty_roots,
    )


def _read(language: str, source: Source) -> Extraction:
    """What the language's extractor makes of `source`, its errors as this module's."""
    try:
        return EXTRACTORS[language](source)
    except SeveralFound as error:
        raise SeveralPackages(str(error)) from None
    except ExtractionError as error:
        raise ProjectError(str(error)) from None


def neighbours_rules(at: Location) -> Path | None:
    """The rules file in `at.repo` when it rules another package than `at.package`: the
    `archkeep.toml` beside `tests/` is about the code it tests."""
    path = find_config(at.repo)
    if path is None or at.package is None:
        return None
    config = load_config(path)
    if (
        config.workspace is None
        and _language(at.repo, config, None, config.tsconfig) == PYTHON.name
        and config.package in (None, at.package)
        and at.package in packages_in(at.repo, config.source_roots)
    ):
        return None
    return path


def _language(repo: Path, config: Config, asked: str | None, tsconfig: str | None) -> str:
    """`--language`, then the rules file; else a tsconfig means TypeScript, and so on for
    each language with a file that marks its repos."""
    chosen = asked or config.language
    if chosen:
        return chosen
    if tsconfig:
        return TYPESCRIPT.name
    marked = (name for name, marker in markers().items() if (repo / marker).is_file())
    return next(marked, DEFAULT.name)


def package_dir(project: Project) -> Path:
    """The directory the model's root id stands for; nested rules files live below it."""
    if LANGUAGES[project.model.language].module_suffix:
        return project.source_root.joinpath(*project.package.split(project.model.separator))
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
    """The `archkeep.toml` files below the package directory: the scopes they hold,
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
            why = f"{scope} is not a package archkeep analyses (excluded, or not a package)"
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
    """Every rules file below `base`, one per folder."""
    found = walk_files(base, lambda name: name in (RULES_FILE, OLD_RULES_FILE))
    return [path for path in found if path == rules_in(path.parent)]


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
    return base / project.config.baseline if project.config.baseline else default_baseline(base)


def scope_baseline_path(scope: Scope) -> Path:
    """The same rule as `baseline_path`, with the nested rules file in place of the root's."""
    base = scope.rules.parent
    return base / scope.config.baseline if scope.config.baseline else default_baseline(base)


def project_report(project: Project, in_workspace: bool = False) -> Report:
    """`archkeep check` for this project and each nested scope, each with its own
    baseline applied when there is one."""
    scopes, notices = nested_scopes(project)
    report = check(project.model, project.config, in_workspace, planned=project.planned)
    old = old_names(project, scopes)
    warnings = (*report.warnings, *_empty_source_root_warnings(project), *notices, *old)
    report = replace(report, warnings=warnings)
    report = _baselined(report, baseline_path(project), project.config.baseline)
    checked = tuple((scope.shown, _scope_report(project, scope, in_workspace)) for scope in scopes)
    return replace(report, scopes=checked)


def old_names(project: Project, scopes: tuple[Scope, ...]) -> list[Notice]:
    """One notice naming the files still called what they were before the rename."""
    rules = [project.config_path, *(scope.rules for scope in scopes)]
    baselines = [baseline_path(project), *map(scope_baseline_path, scopes)]
    old = {OLD_RULES_FILE, OLD_BASELINE_FILE}
    named = {path for path in (*rules, *baselines) if path and path.name in old and path.is_file()}
    return old_name_notices(sorted(shown_path(project, path) for path in named))


def old_name_notices(shown: list[str]) -> list[Notice]:
    """The notice for these files, or none when there are none."""
    if not shown:
        return []
    return [
        Notice(
            "old_name",
            f"archview is now called archkeep: rename {', '.join(shown)}, "
            "and the [archview] tables inside. A later release will stop reading the old names",
        )
    ]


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
        raise ConfigError(f"baseline {path} does not exist; `archkeep check --update-baseline`")
    return report


def _empty_source_root_warnings(project: Project) -> list[Notice]:
    """A `source_roots` entry that did not contribute to the analysed package (issue #10):
    the ones the extractor names, or else those no file of the model lies under."""
    empty = project.empty_roots
    if empty is None:
        files = [n.file for n in project.model.nodes if n.file]
        roots = sorted(set(project.config.source_roots))
        empty = tuple(root for root in roots if not any(_under(root, file) for file in files))
    return [
        Notice(
            "empty_source_root",
            f"source root {root!r} contributed no modules to package {project.package!r}; "
            "only code under the package is analysed",
        )
        for root in empty
    ]


def _under(root: str, file: str) -> bool:
    """Whether `file` lies under `root`, both paths from the repo. `normpath` reads `"./"`,
    a trailing slash and `"a/../a"` without touching the disk."""
    folder = posixpath.normpath(root)
    return folder == "." or file == folder or file.startswith(f"{folder}/")
