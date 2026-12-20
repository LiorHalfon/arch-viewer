"""Where the rule problems show up in a view (requirement V7)."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from archview.model.chains import Chain, type_only
from archview.model.graph import Pair
from archview.model.view import View
from archview.rules.report import Report

ImportKey = tuple[str, str, int]
DRAWN_ELSEWHERE = ("cycle", "zone")


@dataclass(frozen=True, slots=True)
class BrokenRule:
    """A rule one import breaks and why it matters (ADR 0031). When the import only leads
    to what the rule forbids, also the rule's two `ends`, the modules of the `chain` from
    one to the other, and whether only a type checker sees it (ADR 0035)."""

    rule: str
    reason: str | None
    ends: Pair | None = None
    chain: tuple[str, ...] = ()
    type_only: bool = False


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
            for i in () if p.chains else p.imports:
                found[(i.importer, i.imported, i.line)].add(BrokenRule(p.rule, p.reason))
            for c in p.chains:
                ends = (p.components[0], p.components[1])
                rule = BrokenRule(p.rule, p.reason, ends, _modules(c), type_only(c))
                found[(c[0].importer, c[0].imported, c[0].line)].add(rule)
    for _, scope in report.scopes:
        _collect(scope, found)


def _modules(chain: Chain) -> tuple[str, ...]:
    return (chain[0].importer, *(i.imported for i in chain))


def line_rules(imports, broken: dict[ImportKey, frozenset[BrokenRule]]) -> list[dict[str, Any]]:
    """The rules the `imports` behind one line break, once each and sorted, as the
    view's JSON gives them: `[{"rule": ..., "reason": ...}]`, and for a rule broken
    through other code `from`, `to` and the first `chain` the line starts, as the report
    orders them."""
    rules = {
        rule for i in imports for rule in broken.get((i["importer"], i["imported"], i["line"]), ())
    }
    once: dict[tuple[str, str | None, Pair | None], BrokenRule] = {}
    for r in sorted(rules, key=_order):
        once.setdefault((r.rule, r.reason, r.ends), r)
    return [_rule_dict(r) for r in once.values()]


def _order(r: BrokenRule) -> tuple:
    return (r.rule, r.reason or "", r.ends or (), r.type_only, len(r.chain), r.chain)


def _rule_dict(r: BrokenRule) -> dict[str, Any]:
    found: dict[str, Any] = {"rule": r.rule, "reason": r.reason}
    if r.ends:
        found |= {"from": r.ends[0], "to": r.ends[1], "chain": list(r.chain)}
    return found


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
