"""The command line: `archkeep [serve] [path] | graph | check | init | metrics`, and the
agent queries `why | deps | rdeps | cycles`.

`archkeep .` is short for `archkeep serve .`.

Exit codes: 0 success, 1 the check found failing problems (or `why` found no
dependency), 2 the command could not run (bad arguments, unreadable rules, no package).
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import threading
import webbrowser
from dataclasses import asdict, replace
from pathlib import Path
from typing import TYPE_CHECKING

from archkeep.model.cycles import describe_cycle
from archkeep.model.filter import without_tests
from archkeep.model.graph import ExtractionWarning, Model
from archkeep.model.language import LANGUAGES, markers
from archkeep.model.metrics import Metrics
from archkeep.model.plan import PlanError, apply_plan, load_plan
from archkeep.model.query import (
    UnknownName,
    dependencies,
    dependents,
    resolve,
    runtime_only,
    why,
)
from archkeep.model.serialize import view_to_dict
from archkeep.model.view import View, build_view
from archkeep.project import (
    Location,
    Project,
    ProjectError,
    SeveralPackages,
    fresh_baselines,
    locate,
    neighbours_rules,
    open_project,
    project_cycles,
    project_report,
    scope_dir,
    shown_path,
)
from archkeep.render.check import report_to_dict, report_to_text
from archkeep.render.dot import to_dot
from archkeep.render.mermaid import to_mermaid
from archkeep.render.query import (
    cycles_to_dict,
    cycles_to_text,
    neighbours_to_dict,
    neighbours_to_text,
    why_to_dict,
    why_to_text,
)
from archkeep.render.workspace import workspace_to_dict, workspace_to_text
from archkeep.rules.baseline import Baseline
from archkeep.rules.check import check
from archkeep.rules.config import Config, ConfigError
from archkeep.rules.init import infer_rules, infer_scope_rules
from archkeep.rules.overlay import failing_imports, outside_targets, violating_edges
from archkeep.rules.report import Report
from archkeep.rules.rules_file import (
    RULES_FILE,
    config_at,
    find_config,
    load_config,
    load_nested_config,
    parse_nested_config,
    rules_in,
)
from archkeep.workspace import (
    Workspace,
    between_baseline,
    check_workspace,
    open_workspace,
    unread_files,
    workspace_cycles,
    workspace_view,
)

if TYPE_CHECKING:
    from archkeep.server.state import ViewerState

USAGE_ERROR = 2


class UsageError(Exception):
    pass


def _plural(count: int, noun: str) -> str:
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


def _as_text(view: View) -> str:
    children = "1 child" if len(view.nodes) == 1 else f"{len(view.nodes)} children"
    lines = [
        f"{view.root}  {children}, {_plural(len(view.edges), 'edge')}, "
        f"{_plural(len(view.cycles), 'cycle')}",
        "",
    ]
    for node in view.nodes:
        mark = "  *cycle*" if node.in_cycle else ""
        lines.append(
            f"  L{node.layer}  {node.id} ({_plural(node.module_count, 'module')}, "
            f"in {node.fan_in}, out {node.fan_out}){mark}"
        )
    if view.cycles:
        lines += ["", "cycles:"]
        lines += [f"  {describe_cycle(cycle)}" for cycle in view.cycles]
    return "\n".join(lines) + "\n"


def _output_format(args: argparse.Namespace) -> str:
    return args.format or next(
        f for f in ("json", "dot", "mermaid", "text") if getattr(args, f, True)
    )


def _write_view(fmt: str, view: View, report: Report | None) -> None:
    """The view, with the lines that break a rule in `report` marked where `fmt` draws
    lines."""
    if fmt == "json":
        sys.stdout.write(json.dumps(view_to_dict(view), indent=2) + "\n")
    elif fmt == "text":
        sys.stdout.write(_as_text(view))
    else:
        failing = failing_imports(report) if report is not None else frozenset()
        draw = to_dot if fmt == "dot" else to_mermaid
        sys.stdout.write(draw(view, violations=violating_edges(view, failing)))


def _reject_workspace_flags(args: argparse.Namespace, names: tuple[str, ...]) -> None:
    """A workspace root has no single package for these flags to scope down. Silently
    ignoring them would let a user believe they had narrowed the view when they had
    not - `--root` most of all, so it fails loudly rather than quietly doing nothing."""
    for name in names:
        if getattr(args, name, False):
            flag = f"--{name.replace('_', '-')}"
            raise UsageError(f"{flag} needs a single package; drill in with --package first")


def _graph(args: argparse.Namespace) -> int:
    ws = _workspace_root(args)
    return _graph_project(args) if ws is None else _graph_workspace(args, ws)


def _graph_workspace(args: argparse.Namespace, ws: Workspace) -> int:
    _reject_workspace_flags(args, ("root", "hide_tests", "externals", "fold_root_modules"))
    _note_unread(unread_files(ws))
    view = workspace_view(ws)
    fmt = _output_format(args)
    _write_view(fmt, view, check_workspace(ws).between if fmt in ("dot", "mermaid") else None)
    return 0


def _graph_project(args: argparse.Namespace) -> int:
    project = _project_at_root(args)
    model = without_tests(project.model) if args.hide_tests else project.model
    _note_unread(model.unread)
    where = _root(args, project, model)
    report = _graph_report(project)
    keep = outside_targets(report) if report is not None else frozenset()
    view = build_view(
        model, where, externals=args.externals, keep=keep, fold=args.fold_root_modules
    )
    if not view.nodes:
        raise UsageError(_nothing_to_draw(where, model))
    _write_view(_output_format(args), view, report)
    return 0


def _nothing_to_draw(where: str, model: Model) -> str:
    if where == model.project:
        return f"{where} is a single file, so there is nothing inside it to draw"
    return f"{where} has no children to show; drill into a package instead"


def _project_at_root(args: argparse.Namespace) -> Project:
    """The project `graph` and `cycles` draw, which --root may pick among several."""
    if args.root:
        return _query_project(args, [args.root])
    return _query_project(args, [], _SHOWN)


def _root(args: argparse.Namespace, project: Project, model: Model) -> str:
    """Where `graph` and `cycles` start: --root, else the folder the path names, else the
    whole project."""
    return _resolved(model, args.root) if args.root else project.opened or model.project


def _resolved(model: Model, name: str) -> str:
    """`name` as `resolve` reads it - full, or relative to the package - or a usage error."""
    try:
        return resolve(model, name)
    except UnknownName as error:
        raise UsageError(str(error)) from None


def _graph_report(project: Project) -> Report | None:
    """`project_report`, but a broken rules file (an unreadable baseline, say) must not
    stop `graph` from drawing the view - `server/state.py::_analyse` already degrades
    this way for the viewer, and `graph` had ruled the hard failure acceptable before
    that landed. `None` here means the same as "no rules file": no `keep`, no
    violations overlay, just the plain view."""
    try:
        return project_report(project) if project.config_path else None
    except ConfigError:
        return None


def _wants_color() -> bool:
    return sys.stdout.isatty() and "NO_COLOR" not in os.environ


def _workspace_config(args: argparse.Namespace) -> tuple[Path, Config] | None:
    """`args.path`'s resolved repo and parsed rules, when those rules declare
    `[archkeep.workspace]`; `None` when there is no rules file there or no such
    table. The one place that resolves and parses the rules file for this - both
    `_workspace_root` and `_workspace_member` used to do it themselves, and
    `_workspace_member` then had `open_workspace` parse it again."""
    repo = args.path.expanduser().resolve()
    path = args.config or find_config(repo)
    if path is None:
        return None
    config = load_config(path)
    return (repo, config) if config.workspace is not None else None


def _workspace_root(args: argparse.Namespace) -> Workspace | None:
    """`args.path`, opened as a workspace, when its rules declare `[archkeep.workspace]`
    and no `--package` was given to check one package instead of the whole workspace;
    `None` otherwise. Shared with `graph`, `cycles` and `check` (tasks 13, 15)."""
    if args.package:
        return None
    found = _workspace_config(args)
    return open_workspace(found[0], args.config, config=found[1]) if found else None


def _workspace_member(args: argparse.Namespace) -> Project | None:
    """`--package`'s own project, when `args.path` is a workspace root and `--package`
    names one of its members - so `graph`/`cycles` can drill into a package exactly as
    they would inside its own repo. `None` when `args.path` is not a workspace root
    (or no `--package` was given), so the caller falls back to `_open`."""
    if not args.package:
        return None
    found = _workspace_config(args)
    if found is None:
        return None
    ws = open_workspace(found[0], args.config, config=found[1])
    member = next((p for p in ws.packages if p.name == args.package), None)
    if member is None:
        names = ", ".join(p.name for p in ws.packages)
        raise UsageError(f"no package {args.package!r} in workspace {ws.name} (found: {names})")
    return member.project


def _check(args: argparse.Namespace) -> int:
    if args.stop_hook:
        _refuse_plan(args, "--stop-hook: the hook checks the code")
        return _stop_hook(args)
    ws = _workspace_root(args)
    if ws is not None:
        _refuse_plan(args, "a workspace root; check one package's plan")
        return _check_workspace(args, ws)
    if args.update_baseline:
        _refuse_plan(args, "--update-baseline; check one package's plan")
        return _update_baseline(args)
    return _check_project(args)


def _refuse_plan(args: argparse.Namespace, beside: str) -> None:
    if args.plan:
        raise UsageError(f"--plan does not work with {beside}")


def _check_project(args: argparse.Namespace) -> int:
    project, planned = _rules_project(args), None
    if args.plan:
        applied = apply_plan(project.model, load_plan(args.plan))
        project = replace(project, model=applied.model, planned=frozenset(applied.new_imports))
        planned = applied.not_built()
    report = project_report(project)
    if args.format == "json":
        sys.stdout.write(json.dumps(report_to_dict(report, planned), indent=2) + "\n")
    else:
        sys.stdout.write(report_to_text(report, color=_wants_color(), planned=planned))
    return 1 if report.failed else 0


def _update_baseline(args: argparse.Namespace) -> int:
    project = _rules_project(args)
    _note_unread(project.model.unread)
    written = [_write_baseline(path, b) for path, b in fresh_baselines(project)]
    sys.stdout.write("\n".join(written) + "\n")
    return 0


def _check_workspace(args: argparse.Namespace, ws: Workspace) -> int:
    if args.update_baseline:
        return _update_workspace_baseline(ws)
    report = check_workspace(ws)
    if args.format == "json":
        sys.stdout.write(json.dumps(workspace_to_dict(report), indent=2) + "\n")
    else:
        sys.stdout.write(workspace_to_text(report, color=_wants_color()))
    return 1 if report.failed else 0


def _update_workspace_baseline(ws: Workspace) -> int:
    """Each configured package's own baselines, exactly as a single project's
    `--update-baseline` would write them, plus the workspace baseline when
    `[archkeep.workspace].baseline` names one. All are worked out before any is
    written, so a broken rules file in one package leaves every baseline as it was."""
    _note_unread(unread_files(ws))
    fresh = [pair for p in ws.packages if p.has_rules for pair in fresh_baselines(p.project)]
    if ws.rules.baseline:
        fresh.append((ws.root / ws.rules.baseline, between_baseline(ws)))
    written = [_write_baseline(path, baseline) for path, baseline in fresh]
    sys.stdout.write(
        "\n".join(written) + "\n" if written else "no baseline configured; nothing written\n"
    )
    return 0


def _write_baseline(path: Path, baseline: Baseline) -> str:
    path.write_text(baseline.to_json())
    return f"wrote {path} ({len(baseline.entries)} known problems)"


HOOK_BLOCKS = 2  # Claude Code's Stop hook: exit 2 sends stderr back to the agent


def _stop_hook(args: argparse.Namespace) -> int:
    """`check` as a Claude Code Stop hook that never traps the agent (ADR 0009)."""
    if _hook_input().get("stop_hook_active"):
        return 0
    try:
        failed, text = _hook_verdict(args)
    except (UsageError, ProjectError, ConfigError) as error:
        sys.stderr.write(f"archkeep: {error} (not blocking the stop)\n")
        return 0
    if not failed:
        return 0
    sys.stderr.write(text)
    return HOOK_BLOCKS


def _hook_verdict(args: argparse.Namespace) -> tuple[bool, str]:
    """Whether `check` failed for the hook's repo, and its text report."""
    ws = _workspace_root(args)
    if ws is not None:
        ws_report = check_workspace(ws)
        return ws_report.failed, workspace_to_text(ws_report)
    report = project_report(_rules_project(args))
    return report.failed, report_to_text(report)


def _hook_input() -> dict:
    if sys.stdin is None or sys.stdin.isatty():
        return {}
    try:
        data = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _open(args: argparse.Namespace, names: list[str] | None = None) -> Project:
    """The project; with several Python packages, the first name may pick one."""
    options = {"language": args.language, "tsconfig": args.tsconfig}
    try:
        return open_project(args.path, args.package, args.config, **options)
    except SeveralPackages:
        if args.package or not names:
            raise
    try:
        return open_project(args.path, names[0].split(".")[0], args.config, **options)
    except ProjectError:
        raise ProjectError(f"several packages in {args.path}; pick one with --package") from None


_SHOWN = "{opened} is shown; --root {package} shows the rest"


def _note_folder(project: Project, shown: str | None = None) -> None:
    """Say on stderr, where it stays out of the JSON, that a path inside a package stands
    for the whole package, and what that changes in the output (ADR 0034)."""
    if project.opened is None:
        return
    note = "this folder is {opened}, inside the package {package}: all of {package} is read"
    if shown:
        note += f" and {shown}"
    note = note.format(opened=project.opened, package=project.package)
    sys.stderr.write(f"archkeep: {note}\n")


NOTED = 5  # unread files named one by one before the rest are counted


def _note_unread(unread: tuple[ExtractionWarning, ...]) -> None:
    """Say on stderr which files could not be read, beside an output that shows them with no
    imports. `check` says it in its report (A16)."""
    for w in unread[:NOTED]:
        quoted = f": {w.text}" if w.text else ""
        sys.stderr.write(
            f"archkeep: {w.file}:{w.line} could not be read ({w.target}), "
            f"so its imports are missing{quoted}\n"
        )
    if len(unread) > NOTED:
        more = _plural(len(unread) - NOTED, "more file")
        sys.stderr.write(f"archkeep: and {more} could not be read\n")


def _refuse_neighbours_rules(at: Location) -> None:
    rules = neighbours_rules(at)
    if rules is not None:
        raise UsageError(
            f"the rules in {rules} are not about {at.package}; "
            "keep its own in another file, named with --config"
        )


def _rules_project(args: argparse.Namespace) -> Project:
    """The project `check`/`--stop-hook` run on: `--package`'s own member when
    `args.path` is a workspace root, exactly as `_graph`/`_cycles` already drill in."""
    project = _workspace_member(args) or _open(args)
    _note_folder(project)
    if project.config_path is None:
        _refuse_neighbours_rules(Location(project.repo, project.package))
        raise UsageError(
            f"no {RULES_FILE} (or [tool.archkeep] in pyproject.toml) in {project.repo}; "
            "run `archkeep init` first"
        )
    return project


def _filtered(model: Model, args: argparse.Namespace) -> Model:
    """`without_tests`/`runtime_only`, applied as the query commands' flags ask."""
    model = without_tests(model) if args.hide_tests else model
    return runtime_only(model) if args.runtime_only else model


def _query_model(args: argparse.Namespace, names: list[str]) -> Model:
    """The model the queries run on; `--package`'s own member at a workspace root
    (mirroring `_graph`/`_cycles`), else the package may be named by the first query
    name."""
    model = _filtered(_query_project(args, names).model, args)
    _note_unread(model.unread)
    return model


def _query_project(args: argparse.Namespace, names: list[str], shown: str | None = None) -> Project:
    project = _workspace_member(args) or _open(args, names)
    _note_folder(project, shown)
    return project


def _write(args: argparse.Namespace, text: str, data: dict) -> None:
    sys.stdout.write(json.dumps(data, indent=2) + "\n" if args.format == "json" else text)


def _why(args: argparse.Namespace) -> int:
    model = _query_model(args, [args.source, args.target])
    try:
        answer = why(model, resolve(model, args.source), resolve(model, args.target))
    except ValueError as error:
        raise UsageError(str(error)) from None
    _write(args, why_to_text(answer), why_to_dict(answer))
    return 0 if answer.found else 1


def _neighbours(args: argparse.Namespace, outgoing: bool) -> int:
    model = _query_model(args, [args.name])
    name = _resolved(model, args.name)
    found = dependencies(model, name, args.externals) if outgoing else dependents(model, name)
    _write(
        args, neighbours_to_text(name, found, outgoing), neighbours_to_dict(name, found, outgoing)
    )
    return 0


def _cycles(args: argparse.Namespace) -> int:
    ws = _workspace_root(args)
    if ws is not None:
        _reject_workspace_flags(args, ("root", "hide_tests", "runtime_only", "fold_root_modules"))
        _note_unread(unread_files(ws))
        found = workspace_cycles(ws)
        _write(args, cycles_to_text(found, ws.name), cycles_to_dict(found, ws.name))
        return 0
    project = _project_at_root(args)
    model = _filtered(project.model, args)
    _note_unread(model.unread)
    root = _root(args, project, model)
    found = project_cycles(project, model, root, fold=args.fold_root_modules)
    _write(args, cycles_to_text(found, root), cycles_to_dict(found, root))
    return 0


def _init(args: argparse.Namespace) -> int:
    if args.root:
        return _init_scope(args)
    given = args.config if args.config and args.config.is_file() else None
    at = locate(args.path, args.package, given, None, args.language, args.tsconfig)
    if at.folder and not args.config:
        _refuse_neighbours_rules(at)
    existing = given if args.config else find_config(at.repo)
    _refuse_to_overwrite(args, existing)
    config = _init_config(args, existing)
    project = open_project(at.repo, at.package, config=config, language=at.language)
    _note_unread(project.model.unread)
    text = infer_rules(project.model, config, externals=args.externals)
    return _write_rules(args, args.config or at.repo / RULES_FILE, text)


def _refuse_to_overwrite(args: argparse.Namespace, rules: Path | None) -> None:
    if rules and rules.is_file() and not (args.force or args.stdout):
        raise UsageError(f"{rules} already has rules; --force regenerates them")


def _init_config(args: argparse.Namespace, existing: Path | None) -> Config:
    """The settings of the rules file that is there, with what the flags add."""
    config = config_at(existing)
    if args.exclude:
        config = replace(config, exclude=tuple(dict.fromkeys((*config.exclude, *args.exclude))))
    return replace(config, tsconfig=args.tsconfig or config.tsconfig)


def _init_scope(args: argparse.Namespace) -> int:
    """`init --root`: the nested rules file of one package, inferred with the root rules'
    settings, so the edges it writes are the edges `check` reads (#13). A flag that
    shapes that model or the root rules is refused: nothing would write it down."""
    for name in ("config", "exclude", "tsconfig", "language"):
        if getattr(args, name):
            raise UsageError(f"--{name} is for the root rules file; leave it out with --root")
    project = _open(args, [args.root])
    _note_unread(project.model.unread)
    scope = _scope_package(project.model, args.root)
    target = scope_dir(project, scope) / RULES_FILE
    existing = rules_in(target.parent) or target
    _refuse_to_overwrite(args, existing)
    config = _scope_config(project, scope, existing)
    text = infer_scope_rules(project.model, scope, config, externals=args.externals)
    return _write_rules(args, target, text)


def _scope_package(model: Model, name: str) -> str:
    """`name` resolved to a package below the project: one a nested rules file can hold."""
    scope = _resolved(model, name)
    if scope == model.project:
        raise UsageError(f"{scope} is the project; `archkeep init` without --root writes its rules")
    if next(n.kind for n in model.nodes if n.id == scope) != "package":
        raise UsageError(f"{scope} is not a package; only a package has children to rule")
    return scope


def _scope_config(project: Project, scope: str, target: Path) -> Config:
    """The keys the scope takes from the root rules, plus `components` and `ignored` from
    the nested file already at `target`, as the root's `init --force` keeps its own."""
    shown = shown_path(project, target)
    config = parse_nested_config({}, project.config, shown, scope)
    if not target.is_file():
        return config
    kept = load_nested_config(target, project.config, shown, scope)
    return replace(config, components=kept.components, ignored=kept.ignored)


def _write_rules(args: argparse.Namespace, target: Path, text: str) -> int:
    if args.stdout:
        sys.stdout.write(text)
        return 0
    target.write_text(text)
    sys.stdout.write(f"wrote {target}\n")
    return 0


def _metrics(args: argparse.Namespace) -> int:
    project = _workspace_member(args) or _open(args)
    _note_folder(project)
    _note_unread(project.model.unread)
    found = dict(sorted(check(project.model, project.config).metrics.items()))
    _write(args, _metrics_text(found), {name: asdict(m) for name, m in found.items()})
    return 0


def _metrics_text(found: dict[str, Metrics]) -> str:
    """One row per component, the columns lined up."""
    rows = [
        ("component", "Ca", "Ce", "I", "A", "D", "zone"),
        *(_metrics_row(name, m) for name, m in found.items()),
    ]
    widths = [max(map(len, column)) for column in zip(*rows, strict=True)]
    lines = ("  ".join(map(str.ljust, row, widths)).rstrip() for row in rows)
    return "\n".join(lines) + "\n"


def _metrics_row(name: str, m: Metrics) -> tuple[str, ...]:
    ratios = map(_num, (m.instability, m.abstractness, m.distance))
    return (name, str(m.ca), str(m.ce), *ratios, m.zone)


def _num(value: float | None) -> str:
    return "-" if value is None else f"{value:.2f}"


def _free_port(host: str, wanted: int) -> int:
    with socket.socket() as probe:
        try:
            probe.bind((host, wanted))
        except OSError:
            probe.bind((host, 0))
        return probe.getsockname()[1]


def _viewer(args: argparse.Namespace) -> ViewerState:
    """What the viewer shows. `ViewerState` itself opens a plain workspace root as a
    workspace (ADR 0012), so only `--package` at one needs resolving here, exactly as
    `_graph` does."""
    from archkeep.server.state import ViewerState

    member = _workspace_member(args)
    if member is not None:
        return ViewerState(
            member.repo, member.package, member.config_path, member.model.language, None, args.plan
        )
    return ViewerState(
        args.path, args.package, args.config, args.language, args.tsconfig, args.plan
    )


def _serve(args: argparse.Namespace) -> int:
    import uvicorn

    from archkeep.server.app import create_app

    state = _viewer(args)
    if args.watch:
        state.watch()
    port = _free_port(args.host, args.port)
    url = f"http://{args.host}:{port}/"
    if state.project and state.project.opened:
        _note_folder(state.project, "the viewer opens at {opened}")
        url += f"#/{state.project.opened}"
    if state.workspace is not None:
        _note_unread(unread_files(state.workspace))
    elif state.project is not None:
        _note_unread(state.project.model.unread)
    summary = state.summary()
    sys.stdout.write(
        f"archkeep: {summary['project']} ({summary['modules']} modules) at {url}  (Ctrl+C stops)\n"
    )
    sys.stdout.flush()
    if not args.no_open:
        threading.Timer(0.8, webbrowser.open, args=(url,)).start()
    uvicorn.run(create_app(state), host=args.host, port=port, log_level="warning")
    return 0


def _common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "path", nargs="?", default=Path("."), type=Path, help="repo, or a package's folder"
    )
    parser.add_argument("--package", help="top-level package (default: the only one found)")
    parser.add_argument("--config", type=Path, help=f"rules file (default: ./{RULES_FILE})")
    marked = ", ".join(f"{name} if {marker}" for name, marker in markers().items())
    parser.add_argument("--language", choices=list(LANGUAGES), help=f"default: {marked}")
    parser.add_argument("--tsconfig", help="tsconfig to read, relative to the repo")


def _plan_option(parser: argparse.ArgumentParser, help_: str) -> None:
    parser.add_argument(
        "--plan", type=Path, metavar="PATH", help=f"{help_} (a TOML file outside the repo)"
    )


def _query_options(parser: argparse.ArgumentParser) -> None:
    _common(parser)
    parser.add_argument("--format", choices=["text", "json"], default="text")
    parser.add_argument("--hide-tests", action="store_true", help="leave test code out")
    parser.add_argument(
        "--runtime-only",
        action="store_true",
        help="leave out imports only type checkers see (TYPE_CHECKING, import type)",
    )


def _fold_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--fold-root-modules",
        action="store_true",
        help="count the modules directly in a package as one box named after the package",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="archkeep", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    graph = commands.add_parser("graph", help="show the dependency view for one root")
    _common(graph)
    graph.add_argument("--root", help="package to view (default: the whole package)")
    output = graph.add_mutually_exclusive_group()
    output.add_argument("--format", choices=["text", "json", "dot", "mermaid"])
    output.add_argument("--json", action="store_true", help="same as --format json")
    output.add_argument("--dot", action="store_true", help="same as --format dot")
    output.add_argument("--mermaid", action="store_true", help="same as --format mermaid")
    graph.add_argument("--externals", action="store_true", help="show third-party packages")
    graph.add_argument("--hide-tests", action="store_true", help="leave test code out")
    _fold_option(graph)
    graph.set_defaults(run=_graph)

    check_ = commands.add_parser("check", help="check the dependencies against the rules")
    _common(check_)
    check_.add_argument("--format", choices=["text", "json"], default="text")
    check_.add_argument(
        "--update-baseline",
        action="store_true",
        help="record today's failing problems so only new ones fail",
    )
    check_.add_argument(
        "--stop-hook",
        action="store_true",
        help="run as a Claude Code Stop hook: failures go to stderr with exit 2",
    )
    _plan_option(check_, "check the code plus this plan: would it break a rule?")
    check_.set_defaults(run=_check)

    why_ = commands.add_parser("why", help="why does A depend on B: the imports, or a chain")
    why_.add_argument("source", help="module or package (full, or relative to the package)")
    why_.add_argument("target", help="module, package or external package")
    _query_options(why_)
    why_.set_defaults(run=_why)

    for command, outgoing, help_ in (
        ("deps", True, "what a module or package imports"),
        ("rdeps", False, "what imports a module, package or external package"),
    ):
        sub = commands.add_parser(command, help=help_)
        sub.add_argument("name", help="module or package (full, or relative to the package)")
        _query_options(sub)
        if outgoing:
            sub.add_argument("--externals", action="store_true", help="list third-party packages")
        sub.set_defaults(run=lambda args, outgoing=outgoing: _neighbours(args, outgoing))

    cycles = commands.add_parser("cycles", help="the cycles at every level, with a path each")
    _query_options(cycles)
    cycles.add_argument("--root", help="only look under this package")
    _fold_option(cycles)
    cycles.set_defaults(run=_cycles)

    metrics = commands.add_parser("metrics", help="fan-in/out, instability, abstractness, zones")
    _common(metrics)
    metrics.add_argument("--format", choices=["text", "json"], default="text")
    metrics.set_defaults(run=_metrics)

    init = commands.add_parser("init", help="write rules inferred from the current imports")
    _common(init)
    init.add_argument("--root", help="package whose children get a nested rules file")
    init.add_argument("--force", action="store_true", help="regenerate existing rules")
    init.add_argument("--stdout", action="store_true", help="print instead of writing")
    init.add_argument(
        "--exclude", action="append", default=[], metavar="GLOB", help="file glob to leave out"
    )
    init.add_argument(
        "--externals",
        action="store_true",
        help="also write [archkeep.externals] from today's outside imports",
    )
    init.set_defaults(run=_init)

    serve = commands.add_parser("serve", help="open the interactive viewer in the browser")
    _common(serve)
    serve.add_argument("--host", default="127.0.0.1", help="interface to bind (default: localhost)")
    serve.add_argument("--port", type=int, default=8765, help="port (a free one if taken)")
    serve.add_argument("--no-open", action="store_true", help="do not open a browser")
    serve.add_argument("--watch", action="store_true", help="reanalyze when files change")
    _plan_option(serve, "show this plan's components and imports as will be added")
    serve.set_defaults(run=lambda args: _serve(args))
    return parser


COMMANDS = ("graph", "check", "metrics", "init", "serve", "why", "deps", "rdeps", "cycles")


def _with_default_command(argv: list[str]) -> list[str]:
    """`archkeep` and `archkeep <path>` open the viewer (requirement V13)."""
    if not argv or (argv[0] not in COMMANDS and not argv[0].startswith("-")):
        return ["serve", *argv]
    return argv


def main(argv: list[str] | None = None) -> int:
    argv = _with_default_command(sys.argv[1:] if argv is None else list(argv))
    args = build_parser().parse_args(argv)
    try:
        return args.run(args)
    except (UsageError, ProjectError, ConfigError, PlanError) as error:
        sys.stderr.write(f"archkeep: {error}\n")
        return USAGE_ERROR


if __name__ == "__main__":
    sys.exit(main())
