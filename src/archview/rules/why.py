"""Why a broken rule matters: the reasons to change of what it ties together (ADR 0031).

`[archview.change_reason]` gives a component, or a package outside the project, its one
reason to change. When a rule breaks, the two ends' reasons go side by side, so whoever
broke it sees what the import would tie together. A reason explains; it never allows or
forbids anything.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping
from dataclasses import replace

from archview.rules.qualified import owner
from archview.rules.report import Problem

# Problem kinds between two names: their why sets the two ends' reasons side by side.
PAIR_KINDS = ("not_allowed", "forbidden", "outside", "private")


def explained(
    problems: Iterable[Problem], reasons: Mapping[str, str], whole: Collection[str] = ()
) -> list[Problem]:
    """Each problem with why it matters, from the reasons to change of what it ties
    together (ADR 0031): a pair's two ends, a cycle's members. Others get none. `whole`
    names the components and outside packages, which never borrow an owner's reason."""
    if not reasons:
        return list(problems)
    return [replace(p, reason=_why(p, reasons, whole)) for p in problems]


def _why(problem: Problem, reasons: Mapping[str, str], whole: Collection[str]) -> str | None:
    if problem.kind in PAIR_KINDS:
        return pair_why(reasons, problem.components[0], problem.components[1], whole)
    if problem.kind == "cycle":
        return cycle_why(reasons, problem.components, whole)
    return None


def normalize(reason: str) -> str:
    """`"When the business changes."` -> `"the business changes"`: the sentences around it
    say "when" and end it, so a reason written either way reads once. A reason written
    across lines reads as one, since a why is one sentence per line."""
    text = " ".join(reason.split())
    if text[:5].lower() == "when ":
        text = text[5:].lstrip()
    return text.rstrip(".").rstrip()


def reason_of(reasons: Mapping[str, str], name: str, whole: Collection[str] = ()) -> str | None:
    """`name`'s reason to change: its own key, else, for a part, its owner's
    (`domain.order` falls back to `domain`), normalized; None when neither has one.

    A name in `whole` (a component, or a package outside the project) is never a part,
    though it may have a dot: `i18n.ts` is not part of `i18n`, nor `chart.js` of `chart`.
    """
    reason = reasons.get(name)
    if reason is None and name not in whole:
        reason = reasons.get(owner(name))
    return normalize(reason) if reason else None


def pair_why(
    reasons: Mapping[str, str], source: str, target: str, whole: Collection[str] = ()
) -> str | None:
    """Why `source` importing `target` matters, one sentence per line: each end's reason
    to change, then what the import ties `source` to. None when neither end has one."""
    mine, theirs = reason_of(reasons, source, whole), reason_of(reasons, target, whole)
    lines = [f"{source} changes when {mine}"] if mine else []
    if theirs:
        lines += [
            f"{target} changes when {theirs}",
            f"With this import, {source} may have to change when {theirs}",
        ]
    return "\n".join(map(_ended, lines)) or None


def cycle_why(
    reasons: Mapping[str, str], members: tuple[str, ...], whole: Collection[str] = ()
) -> str | None:
    """The reason to change of each member of a cycle that has one, in the cycle's order."""
    lines = [f"{m} changes when {r}" for m in members if (r := reason_of(reasons, m, whole))]
    return "\n".join(map(_ended, lines)) or None


def _ended(sentence: str) -> str:
    """A full stop, unless the reason already ends the sentence with "!" or "?"."""
    return sentence if sentence.endswith(("!", "?")) else f"{sentence}."
