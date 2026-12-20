"""What a check found, as plain data (requirements C3, G4).

Every problem carries the rule it breaks, the components, the concrete imports behind it
and a one-line remedy hint written for an agent with a small context budget. Nothing here
knows how a problem is found, so what renders or overlays a report needs only this.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal

from archview.model.chains import Chain
from archview.model.graph import UNREADABLE_FILE, Import, Pair
from archview.model.metrics import Metrics

ProblemKind = Literal[
    "not_allowed",
    "forbidden",
    "undeclared",
    "cycle",
    "zone",
    "outside",
    "private",
    "undeclared_externals",
]


@dataclass(frozen=True, slots=True)
class Problem:
    kind: ProblemKind
    rule: str
    components: tuple[str, ...]
    count: int
    imports: tuple[Import, ...]
    hint: str
    fails: bool = True
    baselined: int = 0
    # Why the rule matters: each end's reason to change, composed (ADR 0031).
    reason: str | None = None
    # For a rule with `indirect = true`: the chain each of `imports` starts, in the same
    # order (ADR 0035). Empty for a problem with direct imports.
    chains: tuple[Chain, ...] = ()


@dataclass(frozen=True, slots=True)
class Notice:
    kind: str
    message: str


@dataclass(frozen=True, slots=True)
class Report:
    project: str
    components: tuple[str, ...]
    problems: tuple[Problem, ...]
    warnings: tuple[Notice, ...]
    metrics: dict[str, Metrics] = field(default_factory=dict)
    unused: tuple[Pair, ...] = ()
    # (rules file path as shown, report) for each nested rules file under this project
    scopes: tuple[tuple[str, Report], ...] = ()

    @property
    def failing(self) -> int:
        return sum(p.fails for p in self.problems) + sum(r.failing for _, r in self.scopes)

    @property
    def failed(self) -> bool:
        return self.failing > 0

    @property
    def unread(self) -> int:
        """How many files nothing is known of, so that a pass can say what it is worth."""
        return sum(w.kind == UNREADABLE_FILE for w in self.warnings)


@dataclass(frozen=True, slots=True)
class WorkspaceReport:
    """A workspace's check: each package's own report, plus the rules between them.

    Pure report data - nothing here references `workspace.py`, so `render/check.py`
    and its siblings can render `between` (an ordinary `Report`) without depending on
    `workspace`, `project` or `extract`.
    """

    name: str
    packages: tuple[tuple[str, Report], ...]
    between: Report

    @property
    def failed(self) -> bool:
        return self.between.failed or any(report.failed for _, report in self.packages)


def and_join(items: Sequence[str]) -> str:
    """`["a"]` -> "a", `["a", "b"]` -> "a and b", `["a", "b", "c"]` -> "a, b, and c" -
    an Oxford "and" so a serial comma before a trailing "but" cannot be misread as one
    more item in the list (Fix 9, review)."""
    if len(items) <= 1:
        return items[0] if items else ""
    if len(items) == 2:
        return f"{items[0]} and {items[1]}"
    return f"{', '.join(items[:-1])}, and {items[-1]}"


def init_only(packages: Sequence[str]) -> str:
    """What is left of `packages` whose modules all went to other components (issue #23)."""
    return f"only the __init__ of {and_join(packages)}"
