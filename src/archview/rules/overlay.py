"""Where the rule problems show up in a view (requirement V7)."""

from __future__ import annotations

from collections import defaultdict

from archview.model.view import View
from archview.rules.check import Report

ImportKey = tuple[str, str, int]
BrokenRule = tuple[str, str | None]  # the rule's name and why it matters (ADR 0031)
DRAWN_ELSEWHERE = ("cycle", "zone")


def failing_imports(report: Report) -> frozenset[ImportKey]:
    """Every import behind a failing rule problem, in the nested scopes too: a rule
    towards an outside package or another package's private part breaks as much as one
    between components. Cycles and zones are drawn elsewhere."""
    return frozenset(broken_rules(report))


def broken_rules(report: Report) -> dict[ImportKey, frozenset[BrokenRule]]:
    """The rules each import in `failing_imports` breaks, each with its reason, so a
    line in the viewer can say which rule it breaks and why the rule exists."""
    found: dict[ImportKey, set[BrokenRule]] = defaultdict(set)
    _collect(report, found)
    return {key: frozenset(rules) for key, rules in found.items()}


def _collect(report: Report, found: dict[ImportKey, set[BrokenRule]]) -> None:
    for p in report.problems:
        if p.fails and p.kind not in DRAWN_ELSEWHERE:
            for i in p.imports:
                found[(i.importer, i.imported, i.line)].add((p.rule, p.reason))
    for _, scope in report.scopes:
        _collect(scope, found)


def line_rules(imports, broken: dict[ImportKey, frozenset[BrokenRule]]) -> list[dict]:
    """The rules the `imports` behind one line break, once each and sorted, as the
    view's JSON gives them: `[{"rule": ..., "reason": ...}]`."""
    rules = {
        rule for i in imports for rule in broken.get((i["importer"], i["imported"], i["line"]), ())
    }
    return [
        {"rule": r, "reason": why} for r, why in sorted(rules, key=lambda r: (r[0], r[1] or ""))
    ]


def violating_edges(view: View, failing: frozenset[ImportKey]) -> set[tuple[str, str]]:
    """Edges of the view with at least one failing import behind them, at any depth."""
    return {
        (e.source, e.target)
        for e in view.edges
        if any((i.importer, i.imported, i.line) in failing for i in e.imports)
    }


def outside_targets(report: Report) -> frozenset[str]:
    """Names behind a failing outside/forbidden problem, for `build_view`'s `keep`, in
    the nested scopes too.

    A `build_view` intersects this with the packages actually imported from outside,
    so a `forbidden` problem between two internal components contributes nothing.
    """
    own = frozenset(
        p.components[1] for p in report.problems if p.fails and p.kind in ("outside", "forbidden")
    )
    return own.union(*(outside_targets(scope) for _, scope in report.scopes))
