"""What the viewer is looking at: one analysed project, or a workspace of several,
with their views cached per (package, root).

A plan (ADR 0025) lives only in this object: the file given to `--plan`, read into
memory, and the plans the viewer sends in its URL. Two servers on one repo share
nothing, so neither sees the other's plan.
"""

from __future__ import annotations

import json
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, replace
from functools import cache, partial
from pathlib import Path
from typing import Any

from archview.model.filter import without_tests
from archview.model.graph import Model
from archview.model.index import index_of
from archview.model.metrics import DEFAULT_THRESHOLD
from archview.model.names import last
from archview.model.plan import (
    Applied,
    Plan,
    PlanError,
    apply_plan,
    load_plan,
    plan_from_data,
    removed_edges,
    with_removals,
)
from archview.model.serialize import view_to_dict
from archview.model.view import View, build_view, tangled_packages
from archview.project import (
    Project,
    baseline_path,
    nested_scopes,
    open_project,
    package_dir,
    project_report,
    rules_files,
    scope_baseline_path,
    walk_files,
)
from archview.render.check import report_to_dict
from archview.render.dot import to_dot, to_layout_dot
from archview.render.mermaid import to_mermaid
from archview.render.workspace import workspace_to_dict
from archview.rules.check import Report, WorkspaceReport
from archview.rules.config import ConfigError, find_config, load_config
from archview.rules.overlay import (
    BrokenRule,
    ImportKey,
    broken_rules,
    line_rules,
    outside_targets,
    violating_edges,
)
from archview.workspace import Workspace, check_workspace, open_workspace, workspace_view

POLL_SECONDS = 1.0
LINK_PLANS = 8  # plans from the viewer's URL kept analysed, the most recent first

SOURCE_SUFFIXES = {
    "python": (".py",),
    "typescript": (".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs", ".json"),
}


def source_files(root: Path, suffixes: tuple[str, ...]) -> list[Path]:
    """Files to watch below `root`, skipping node_modules and hidden directories."""
    return walk_files(root, lambda name: name.endswith(suffixes))


class NotFound(Exception):
    pass


@dataclass(slots=True)
class _Analysis:
    """Everything one open `Project` needs to serve views and source: its check
    report (when it has rules), the outside names a rule violation must keep
    visible even without `--externals` (ADR 0011), and the packages with a cycle
    somewhere inside. Shared by a plain repo (keyed `None`) and every member of
    a workspace (keyed by package name)."""

    project: Project
    report: Report | None
    rules_error: str | None
    failing: frozenset[ImportKey]
    broken: dict[ImportKey, frozenset[BrokenRule]]
    keep: frozenset[str]
    parents: set[str]
    tangled: frozenset[str]
    applied: Applied | None = None  # the plan, when the model is code plus plan
    models: dict[bool, Model] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.models.setdefault(False, self.project.model)

    def model(self, hide_tests: bool) -> Model:
        if hide_tests not in self.models:
            self.models[hide_tests] = without_tests(self.project.model)
        return self.models[hide_tests]


@dataclass(frozen=True, slots=True)
class _Drawn:
    """A view with what the page gets of it, and its DOT export: every line with its
    count and marks, written the first time someone asks for it."""

    view: View
    payload: dict[str, Any]
    dot: Callable[[], str]


def _analyse(project: Project, applied: Applied | None = None) -> _Analysis:
    if applied is not None:
        project = replace(project, model=applied.model, planned=frozenset(applied.new_imports))
    report, rules_error = None, None
    if project.config_path is not None:
        try:
            report = project_report(project)
        except ConfigError as error:
            rules_error = str(error)
    broken = broken_rules(report) if report else {}
    return _Analysis(
        project=project,
        report=report,
        rules_error=rules_error,
        failing=frozenset(broken),
        broken=broken,
        keep=outside_targets(report) if report else frozenset(),
        parents={n.parent for n in project.model.nodes if n.parent},
        tangled=tangled_packages(project.model),
        applied=applied,
    )


def _project_signature(project: Project) -> list[tuple[str, float]]:
    language = project.model.language
    root = project.repo if language == "typescript" else project.source_root / project.package
    files = source_files(root, SOURCE_SUFFIXES.get(language, (".py",)))
    extra = [p for p in (project.config_path, baseline_path(project)) if p and p.is_file()]
    every = (*files, *extra, *_nested_files(project))
    # `exists` follows symlinks, so a dangling one (an editor lock file) is skipped.
    return [(str(p), p.stat().st_mtime_ns) for p in every if p.exists()]


def _nested_files(project: Project) -> list[Path]:
    """The nested rules files and their baselines. A broken nested file stops
    `nested_scopes`, so then the rules files alone are watched, and fixing one reloads."""
    found = rules_files(package_dir(project))
    try:
        scopes, _ = nested_scopes(project)
    except ConfigError:
        return found
    return [*found, *(b for b in map(scope_baseline_path, scopes) if b.is_file())]


def _is_workspace_root(repo: Path, package: str | None, config_path: Path | None) -> bool:
    """Mirrors `cli._workspace_root`'s condition, for a plain `(repo, package,
    config_path)` triple rather than an `argparse.Namespace` - the server has no
    parsed args of its own, and `reload()` must be able to redo this check on
    every watch-triggered reanalysis."""
    if package is not None:
        return False
    path = config_path or find_config(repo)
    return path is not None and load_config(path).workspace is not None


class ViewerState:
    """The project or workspace the viewer is looking at, with its cached views."""

    def __init__(
        self,
        repo: Path,
        package: str | None = None,
        config_path: Path | None = None,
        language: str | None = None,
        tsconfig: str | None = None,
        plan_path: Path | None = None,
    ):
        self._args = (repo, package, config_path)
        self._language, self._tsconfig = language, tsconfig
        self._plan_path = plan_path
        self._plan: Plan | None = None
        self._link_plans: OrderedDict[str, _Analysis] = OrderedDict()
        self._lock = threading.RLock()
        self.generation = 0
        self.watching = False
        self.error: str | None = None
        self.reload()

    # ---------- analysis ----------

    def reload(self) -> None:
        """Re-read the source, the rules and the baseline; views are rebuilt on demand.

        A workspace table at the root (and no `--package`) opens every member
        package; otherwise this is a plain, single-project repo, exactly as before.
        """
        repo, package, config_path = self._args
        root = Path(repo).expanduser().resolve()
        plan = load_plan(self._plan_path) if self._plan_path else None
        with self._lock:
            if _is_workspace_root(root, package, config_path):
                if plan is not None:
                    raise PlanError(
                        "--plan works on one package; at a workspace root, add --package"
                    )
                self._reload_workspace(root, config_path)
            else:
                self._reload_project(plan)
            self._plan = plan
            self._link_plans.clear()
            self._views: dict[tuple, _Drawn] = {}
            self._top: _Drawn | None = None
            self.generation += 1
            self.error = None

    def _reload_project(self, plan: Plan | None) -> None:
        repo, package, config_path = self._args
        project = open_project(
            repo, package, config_path, language=self._language, tsconfig=self._tsconfig
        )
        analysis = _analyse(project, apply_plan(project.model, plan) if plan else None)
        self.workspace: Workspace | None = None
        self.project: Project | None = project
        self._packages: dict[str | None, _Analysis] = {None: analysis}
        self._workspace_report: WorkspaceReport | None = None
        self._workspace_rules_error: str | None = None

    def _reload_workspace(self, root: Path, config_path: Path | None) -> None:
        ws = open_workspace(root, config_path)
        packages: dict[str | None, _Analysis] = {p.name: _analyse(p.project) for p in ws.packages}
        self.workspace = ws
        self.project = None
        self._packages = packages
        try:
            self._workspace_report = check_workspace(ws)
            self._workspace_rules_error = None
        except ConfigError as error:
            self._workspace_report = None
            self._workspace_rules_error = str(error)

    def _analysis(self, package: str | None, plan: str | None = None) -> _Analysis:
        if plan:
            return self._link_plan(package, plan)
        if package in self._packages:
            return self._packages[package]
        if self.workspace is None:
            table = self._packages[None].project.config.table
            raise NotFound(f"{package!r} is not a package; this repo has no [{table}.workspace]")
        names = ", ".join(p.name for p in self.workspace.packages)
        raise NotFound(
            f"no package {package!r} in workspace {self.workspace.name} (found: {names})"
        )

    def _link_plan(self, package: str | None, text: str) -> _Analysis:
        """The code plus the `--plan` file plus the plan in the viewer's URL (JSON of
        the plan file's shape), analysed once and kept for the next few requests."""
        if self.project is None or package is not None:
            raise PlanError("a plan works on one package, not a workspace")
        with self._lock:
            if text in self._link_plans:
                self._link_plans.move_to_end(text)
                return self._link_plans[text]
            try:
                data = json.loads(text)
            except ValueError:
                raise PlanError("the plan in the link is not JSON") from None
            plan = (self._plan or Plan()) + plan_from_data(data, "from the link")
            analysis = _analyse(self.project, apply_plan(self.project.model, plan))
            self._link_plans[text] = analysis
            while len(self._link_plans) > LINK_PLANS:
                self._link_plans.popitem(last=False)
            return analysis

    def _failing_for(self, package: str | None, plan: str | None = None) -> frozenset[ImportKey]:
        return frozenset(self._broken_for(package, plan))

    def _broken_for(
        self, package: str | None, plan: str | None = None
    ) -> dict[ImportKey, frozenset[BrokenRule]]:
        if package is None and self.workspace is not None:
            report = self._workspace_report
            return broken_rules(report.between) if report else {}
        return self._analysis(package, plan).broken

    # ---------- watching (V9) ----------

    def _signature(self) -> tuple:
        parts: list[tuple[str, float]] = [
            entry
            for analysis in self._packages.values()
            for entry in _project_signature(analysis.project)
        ]
        if self.workspace is not None:
            rules = self.workspace.config.workspace
            extra = [find_config(self.workspace.root)]
            if rules and rules.baseline:
                extra.append(self.workspace.root / rules.baseline)
            parts += [(str(p), p.stat().st_mtime_ns) for p in extra if p and p.is_file()]
        plan = Path(self._plan_path) if self._plan_path else None
        if plan is not None and plan.is_file():
            parts.append((str(plan), plan.stat().st_mtime_ns))
        return tuple(parts)

    def watch(self, interval: float = POLL_SECONDS) -> None:
        """Poll every package's source tree and reanalyze on change, in a daemon thread."""
        self.watching = True
        seen = self._signature()

        def loop() -> None:
            nonlocal seen
            while True:
                time.sleep(interval)
                try:
                    current = self._signature()
                    if current != seen:
                        seen = current
                        self.reload()
                except Exception as error:  # keep serving the last good analysis
                    self.error = f"reanalysis failed: {error}"

        threading.Thread(target=loop, name="archview-watch", daemon=True).start()

    # ---------- payloads ----------

    def summary(self) -> dict[str, Any]:
        if self.workspace is not None:
            return self._workspace_summary(self.workspace)
        return self._project_summary()

    def _project_summary(self) -> dict[str, Any]:
        analysis = self._packages[None]
        project = self.project or analysis.project  # the code alone, for the counts
        report = analysis.report
        found: dict[str, Any] = {
            "project": project.package,
            "repo": project.repo.name,
            "language": project.model.language,
            "separator": project.model.separator,
            "rules": project.config_path.name if project.config_path else None,
            "rules_error": analysis.rules_error,
            "modules": sum(1 for n in project.model.nodes if n.file),
            "imports": len(project.model.imports),
            "generation": self.generation,
            "watching": self.watching,
            "error": self.error,
            "failing": report.failing if report else 0,
            "warnings": [asdict(w) for w in project.model.warnings],
            "workspace": False,
        }
        if analysis.applied is not None:
            found["plan"] = analysis.applied.not_built()
        return found

    def _workspace_summary(self, ws: Workspace) -> dict[str, Any]:
        analyses = [self._packages[p.name] for p in ws.packages]
        between = self._workspace_report.between if self._workspace_report else None
        failing = between.failing if between else 0
        failing += sum(a.report.failing for a in analyses if a.report)
        return {
            "project": ws.name,
            "repo": ws.root.name,
            "language": None,
            "separator": None,
            "rules": ws.config.path,
            "rules_error": self._workspace_rules_error,
            "modules": sum(sum(1 for n in a.project.model.nodes if n.file) for a in analyses),
            "imports": sum(len(a.project.model.imports) for a in analyses),
            "generation": self.generation,
            "watching": self.watching,
            "error": self.error,
            "failing": failing,
            "warnings": [asdict(w) for a in analyses for w in a.project.model.warnings],
            "workspace": True,
            "packages": [p.name for p in ws.packages],
        }

    def check(self, package: str | None = None, plan: str | None = None) -> dict[str, Any]:
        if package is None and self.workspace is not None and not plan:
            if self._workspace_report is None:
                raise NotFound(self._workspace_rules_error or "no rules file; run `archview init`")
            return workspace_to_dict(self._workspace_report)
        analysis = self._analysis(package, plan)
        if analysis.report is None:
            raise NotFound(analysis.rules_error or "no rules file; run `archview init`")
        applied = analysis.applied
        return report_to_dict(analysis.report, applied.not_built() if applied else None)

    def _view(
        self,
        package: str | None,
        root: str | None,
        externals: bool,
        hide_tests: bool,
        plan: str | None = None,
    ) -> _Drawn:
        if package is None and self.workspace is not None and not plan:
            return self._top_view(self.workspace)
        analysis = self._analysis(package, plan)
        root = root or analysis.project.package
        if root not in analysis.parents:
            raise NotFound(f"{root} is not a package of {analysis.project.package}")
        key = (package, root, externals, hide_tests, plan or None)
        with self._lock:
            if key not in self._views:
                project = analysis.project
                view = build_view(
                    analysis.model(hide_tests),
                    root,
                    externals,
                    project.config.metrics.threshold,
                    keep=analysis.keep,
                    planned=project.planned,
                )
                self._views[key] = self._draw(view, analysis)
            return self._views[key]

    def _top_view(self, ws: Workspace) -> _Drawn:
        with self._lock:
            if self._top is None:
                self._top = self._draw_top(workspace_view(ws), ws.name)
            return self._top

    def view(
        self,
        root: str | None = None,
        externals: bool = False,
        hide_tests: bool = False,
        package: str | None = None,
        plan: str | None = None,
    ) -> dict:
        return self._view(package, root, externals, hide_tests, plan).payload

    def _draw(self, view: View, analysis: _Analysis) -> _Drawn:
        violations = violating_edges(view, analysis.failing)
        applied = analysis.applied
        sep = analysis.project.model.separator
        drawn = with_removals(view, applied.removed, sep) if applied else view
        data = view_to_dict(drawn)
        for node in data["nodes"]:
            node["has_children"] = node["id"] in analysis.parents
            node["tangled"] = node["id"] in analysis.tangled
        for edge in data["edges"]:
            edge["violation"] = (edge["source"], edge["target"]) in violations
            edge["rules"] = line_rules(edge["imports"], analysis.broken)
            for imp in edge["imports"]:
                imp["violation"] = (
                    imp["importer"],
                    imp["imported"],
                    imp["line"],
                ) in analysis.failing
        marks = _plan_marks(view, data, applied) if applied else {}
        # A package's own root has no parent in its own model; in a workspace, "up"
        # from there leaves the package for the workspace top (ADR 0012).
        parent = index_of(analysis.project.model).nodes[view.root].parent
        if parent is None and self.workspace is not None:
            parent = self.workspace.name
        data["parent"] = parent
        data["dot"] = to_layout_dot(drawn, analysis.tangled, marks.get("planned", ()))
        data["project"] = analysis.project.package
        data["separator"] = analysis.project.model.separator
        data["language"] = analysis.project.model.language
        data["threshold"] = analysis.project.config.metrics.threshold
        dot = cache(partial(to_dot, drawn, analysis.tangled, violations, **marks))
        return _Drawn(view, data, dot)

    def _draw_top(self, view: View, name: str) -> _Drawn:
        """The workspace's top-level view: each node a package, always drillable."""
        broken = self._broken_for(None)
        failing = frozenset(broken)
        violations = violating_edges(view, failing)
        tangled = {name for name, analysis in self._packages.items() if name in analysis.tangled}
        data = view_to_dict(view)
        for node in data["nodes"]:
            node["has_children"] = True
            node["tangled"] = node["id"] in tangled
        for edge in data["edges"]:
            edge["violation"] = (edge["source"], edge["target"]) in violations
            edge["rules"] = line_rules(edge["imports"], broken)
            for imp in edge["imports"]:
                imp["violation"] = (imp["importer"], imp["imported"], imp["line"]) in failing
        data["parent"] = None
        data["dot"] = to_layout_dot(view, tangled)
        data["project"] = name
        data["separator"] = "."
        data["language"] = None
        data["threshold"] = DEFAULT_THRESHOLD
        return _Drawn(view, data, cache(partial(to_dot, view, tangled, violations)))

    def export(
        self,
        root: str | None,
        fmt: str,
        externals: bool,
        hide_tests: bool,
        package: str | None = None,
        plan: str | None = None,
    ) -> str:
        drawn = self._view(package, root, externals, hide_tests, plan)
        if fmt == "dot":
            return drawn.dot()
        if fmt == "mermaid":
            failing = self._failing_for(package, plan)
            return to_mermaid(drawn.view, violating_edges(drawn.view, failing))
        raise NotFound(f"unknown export format {fmt!r}")

    def tree(
        self,
        root: str | None = None,
        hide_tests: bool = False,
        package: str | None = None,
        plan: str | None = None,
    ) -> dict[str, Any]:
        """The packages and modules under a root, nested, packages first (V15)."""
        if package is None and self.workspace is not None and not plan:
            raise NotFound("pick a package: the workspace top level has no file tree")
        analysis = self._analysis(package, plan)
        added = analysis.applied.added if analysis.applied else frozenset()
        root = root or analysis.project.package
        model = analysis.model(hide_tests)
        index = index_of(model)
        if root not in analysis.parents or root not in index.nodes:
            raise NotFound(f"{root} is not a package of {analysis.project.package}")

        def item(node) -> dict[str, Any]:
            kids = sorted(
                index.children.get(node.id, ()), key=lambda n: (n.kind != "package", n.id)
            )
            found = {
                "id": node.id,
                "name": last(node.id, model.separator),
                "kind": node.kind,
                "abstract": node.abstract,
                "tangled": node.id in analysis.tangled,
                "children": [item(k) for k in kids],
            }
            if node.id in added:
                found["planned"] = True
            return found

        return {**item(index.nodes[root]), "parent": index.nodes[root].parent}

    def source(self, module: str, package: str | None = None) -> dict[str, Any]:
        if package is None and self.workspace is not None:
            package = self._owner(module)
        analysis = self._analysis(package)
        applied = analysis.applied
        if applied is not None and module in applied.added:
            raise NotFound(f"{module} is planned; it has no source file yet")
        index = index_of(analysis.project.model)
        node = index.nodes.get(module)
        if node is None or node.file is None:
            raise NotFound(f"{module} has no source file")
        path = analysis.project.repo / node.file
        return {
            "module": module,
            "file": node.file,
            "abstract": node.abstract,
            "text": path.read_text(errors="replace"),
            "imports": [
                {**asdict(i), "violation": (i.importer, i.imported, i.line) in analysis.failing}
                for i in index.made_by.get(module, ())
                if not (applied and applied.is_planned(i))
            ],
            "warnings": [asdict(w) for w in index.warnings.get(module, ())],
        }

    def _owner(self, module: str) -> str:
        """The workspace package whose model holds `module`. The rules panel at the
        workspace top level lists imports from every package without naming one."""
        for name, analysis in self._packages.items():
            if name is not None and any(n.id == module for n in analysis.project.model.nodes):
                return name
        raise NotFound(f"{module} has no source file")


def _plan_marks(view: View, data: dict[str, Any], applied: Applied) -> dict[str, Any]:
    """Mark what the plan adds as `planned` and what it takes out as `removing`, in
    `data` (the payload of `view` plus the lines the plan removes), and return the
    same marks for `to_dot`. Keys are only added when true, so a view
    without a plan reads exactly as before."""
    sep = applied.model.separator
    kept = {(e.source, e.target) for e in view.edges}
    gone = removed_edges(view, applied.removed, sep)
    planned_nodes: set[str] = set()
    planned_edges: set[tuple[str, str]] = set()
    removing: set[tuple[str, str]] = set()
    for node in data["nodes"]:
        if node["id"] in applied.added:
            node["planned"] = True
            planned_nodes.add(node["id"])
        if node["id"] in applied.notes:
            node["note"] = applied.notes[node["id"]]
    for edge in data["edges"]:
        pair = (edge["source"], edge["target"])
        if pair not in kept:
            edge["removing"] = True
            removing.add(pair)
            for imp in edge["imports"]:
                imp["removing"] = True
            continue
        for imp in edge["imports"]:
            key = (imp["importer"], imp["imported"], imp["line"], imp["file"])
            if key in applied.planned_keys:
                imp["planned"] = True
        if all(imp.get("planned") for imp in edge["imports"]):
            edge["planned"] = True
            planned_edges.add(pair)
        edge["imports"] += [
            {**asdict(i), "violation": False, "removing": True} for i in gone.get(pair, [])
        ]
    return {"planned": planned_nodes, "planned_edges": planned_edges, "removing": removing}
