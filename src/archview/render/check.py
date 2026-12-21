"""Render a check report as text for humans or JSON for agents and CI (requirement C5)."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from archview.model.cycles import describe_cycle
from archview.model.graph import Import
from archview.rules.report import Problem, Report

EXAMPLES = 5
RED, YELLOW, DIM, RESET = "\033[31m", "\033[33m", "\033[2m", "\033[0m"

LABELS = {
    "not_allowed": "VIOLATION",
    "forbidden": "FORBIDDEN",
    "undeclared": "UNDECLARED",
    "cycle": "CYCLE",
    "zone": "ZONE",
    "outside": "OUTSIDE",
    "private": "PRIVATE",
    "undeclared_externals": "UNDECLARED EXTERNALS",
}
ZONE_NAMES = {"pain": "the zone of pain", "useless": "the zone of uselessness"}
# Problem kinds rendered as "A -> B" in text and as from/to in JSON.
PAIRS = ("not_allowed", "forbidden", "outside", "private")


def report_to_dict(report: Report, planned: dict[str, Any] | None = None) -> dict[str, Any]:
    """The report as JSON; `planned` is what a plan adds that the code does not have
    yet (`archview check --plan`), listed for information and never failing."""
    found: dict[str, Any] = {
        "project": report.project,
        "ok": not report.failed,
        "components": list(report.components),
        "problems": [_problem_dict(p) for p in report.problems],
        "warnings": [asdict(w) for w in report.warnings],
        "metrics": {name: asdict(m) for name, m in sorted(report.metrics.items())},
        "unused_allowances": [{"from": s, "to": t} for s, t in report.unused],
        "scopes": [{"rules": shown, **report_to_dict(scope)} for shown, scope in report.scopes],
    }
    if planned is not None:
        found["planned_not_built"] = planned
    return found


def _problem_dict(problem: Problem) -> dict[str, Any]:
    pair = problem.kind in PAIRS
    found: dict[str, Any] = {
        "kind": problem.kind,
        "rule": problem.rule,
        "from": problem.components[0] if pair else None,
        "to": problem.components[1] if pair else None,
        "components": list(problem.components),
        "count": problem.count,
        "fails": problem.fails,
        "baselined": problem.baselined,
        "reason": problem.reason,
        "hint": problem.hint,
        "imports": [asdict(i) for i in problem.imports],
    }
    if problem.chains:  # only a rule with `indirect = true` has them (ADR 0035)
        found["chains"] = [[asdict(i) for i in chain] for chain in problem.chains]
    return found


def _plural(count: int, noun: str) -> str:
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


def _headline(problem: Problem, report: Report) -> str:
    label = LABELS[problem.kind]
    c = problem.components
    if problem.kind == "cycle":
        return f"{label} {describe_cycle(c)} ({_plural(problem.count, 'edge')})"
    if problem.kind == "zone":
        return f"{label} {c[0]} is in {ZONE_NAMES[report.metrics[c[0]].zone]}"
    if problem.kind in ("undeclared", "undeclared_externals"):
        return f"{label} {c[0]} is not in [{problem.rule}]"
    assert problem.kind in PAIRS
    reason = "forbidden by" if problem.kind == "forbidden" else "not allowed by"
    count = _plural(problem.count, "import")
    if problem.chains:
        count = f"indirect, {_lead_there(count, problem.count)}"
    return f"{label} {c[0]} -> {c[1]} ({count}) {reason} [{problem.rule}]"


def _lead_there(imports: str, count: int) -> str:
    return f"{imports} {'leads' if count == 1 else 'lead'} there"


def _problem_lines(problem: Problem, report: Report, paint) -> list[str]:
    headline = _headline(problem, report)
    if not problem.fails and problem.baselined:
        return [paint(DIM, f"known: {headline}  (in the baseline)")]
    if not problem.fails:
        headline += "  (reported only: switched off in the rules)"
    lines = [paint(RED if problem.fails else YELLOW, headline)]
    if problem.baselined:
        lines.append(f"  (new imports only; {problem.baselined} more are in the baseline)")
    lines += _chain_lines(problem, paint) if problem.chains else _import_lines(problem, paint)
    return [*lines, *_why_lines(problem.reason), f"  hint: {problem.hint}"]


def _why_lines(reason: str | None) -> list[str]:
    if not reason:
        return []
    first, *rest = reason.split("\n")
    return [f"  why: {first}", *(f"       {line}" for line in rest)]


def _import_lines(problem: Problem, paint) -> list[str]:
    shown = problem.imports[:EXAMPLES]
    width = max((len(f"{i.file}:{i.line}") for i in shown), default=0)
    lines = [f"  {_import_line(i, paint, width)}" for i in shown]
    if len(problem.imports) > EXAMPLES:
        lines.append(f"  ... and {len(problem.imports) - EXAMPLES} more (--format json lists all)")
    return lines


def _chain_lines(problem: Problem, paint) -> list[str]:
    """The first chain, each step further in than the import that leads to it."""
    lines = [f"{'  ' * n}{_import_line(i, paint)}" for n, i in enumerate(problem.chains[0], 1)]
    more = len(problem.chains) - 1
    if more:
        rest = _lead_there(f"{more} more {'import' if more == 1 else 'imports'}", more)
        lines.append(f"  ... and {rest} (--format json lists all)")
    return lines


def _import_line(i: Import, paint, width: int = 0) -> str:
    target = "" if i.imported in i.text else paint(DIM, f"  [{i.imported}]")
    return f"{f'{i.file}:{i.line}'.ljust(width)}  {i.text.strip()}{target}"


def _painter(color: bool):
    def paint(code: str, text: str) -> str:
        return f"{code}{text}{RESET}" if color else text

    return paint


def report_to_text(
    report: Report, color: bool = False, planned: dict[str, Any] | None = None
) -> str:
    paint = _painter(color)
    lines = _own_lines(report, paint)
    for shown, scope in report.scopes:
        lines += _scope_section(shown, scope, color)
    if planned is not None:
        lines += _planned_lines(planned, paint)
    lines.append(_total(report, paint))
    return "\n".join(lines) + "\n"


def _planned_lines(planned: dict[str, Any], paint) -> list[str]:
    """What the plan adds or removes that the code has not done yet. For information:
    the problems above already count the plan."""
    items = [f"  component {c}" for c in planned["components"]]
    items += [f"  import {i['from']} -> {i['to']}" for i in planned["imports"]]
    items += [f"  remove {r['from']} -> {r['to']}" for r in planned["removes"]]
    if not items:
        return [paint(DIM, f"plan {planned['plan']}: all built")]
    return [paint(DIM, f"planned, not built ({planned['plan']}):"), *(paint(DIM, i) for i in items)]


def _own_lines(report: Report, paint) -> list[str]:
    """This report's problems and warnings, without any total or nested scope."""
    lines: list[str] = []
    for problem in report.problems:
        lines += _problem_lines(problem, report, paint)
    for warning in report.warnings:
        lines.append(paint(YELLOW, f"warning: {warning.message}"))
    return lines


def _scope_section(shown: str, scope: Report, color: bool) -> list[str]:
    """A nested scope: a header, then its own lines indented under it."""
    status = "ok" if not scope.failing else _plural(scope.failing, "problem")
    header = f"{scope.project} ({shown})  {status}"
    lines = [_painter(color and bool(scope.failing))(RED, header)]
    body = report_to_text(scope, color).rstrip("\n").split("\n")[:-1]
    return lines + [f"  {line}" for line in body]


def _total(report: Report, paint) -> str:
    components = _plural(len(report.components), "component")
    if report.scopes:
        components += f" and {_plural(len(report.scopes), 'nested scope')}"
    reports = (report, *(scope for _, scope in report.scopes))
    known = sum(bool(p.baselined) for r in reports for p in r.problems)
    if known:
        components += f", {known} known in the baseline"
    if report.failing:
        return paint(RED, f"{_plural(report.failing, 'problem')} in {components}. exit 1")
    return f"ok: {report.project}, {components}, no failing problems{but_unread(report.unread)}"


def but_unread(files: int) -> str:
    """A pass that did not see every file says so in its last line, the one people read."""
    return f", but {_plural(files, 'file')} could not be read" if files else ""
