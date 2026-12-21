"""The notices of a check: what it could not read, and what in the rules does nothing
(ADR 0014). They never fail a check, so each one has to be worth reading: one function
below per kind, in the order the report shows them.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Collection, Iterable, Iterator
from dataclasses import dataclass

from archview.model.graph import UNREADABLE_FILE, ExtractionWarning, Model, Pair
from archview.model.index import index_of
from archview.rules.components import ComponentMap
from archview.rules.config import ALL_COMPONENTS, Config, Exemption, grants
from archview.rules.edges import Edges, Leftover
from archview.rules.qualified import Names, part, places, rule_names
from archview.rules.report import Notice, and_join, init_only

# How an extractor warning reads in the report; the viewer uses the same words.
WARNING_LABELS = {
    "dynamic_import": "dynamic import",
    "unresolved_import": "unresolved import",
    UNREADABLE_FILE: "unreadable file",
}


@dataclass(frozen=True, slots=True)
class Checked:
    """What a check worked out on its way, as far as the notices need it."""

    model: Model
    whole: Model
    """The whole project: `model` again, unless that is a nested scope."""
    config: Config
    components: ComponentMap
    present: tuple[str, ...]
    names: Names
    edges: Edges
    left: dict[str, Leftover]
    chained: Collection[str]
    """The names only an indirect rule knows, since they are outside a nested scope."""
    in_workspace: bool

    @property
    def external(self) -> frozenset[str]:
        return index_of(self.model).external


def notices(seen: Checked) -> tuple[Notice, ...]:
    """Every notice of one check, each said once."""
    found = (
        *_no_rules(seen),
        *_unknown_in_allowed(seen),
        *_unknown_in_externals(seen),
        *_partial_externals(seen),
        *_stray_reasons(seen),
        *_missing_reasons(seen),
        *_unknown_in_forbidden(seen),
        *_public_ignored(seen),
        *_unused_exceptions(seen),
        *map(unchecked, seen.model.warnings),
        *_unmatched_patterns(seen),
    )
    return tuple(dict.fromkeys(found))


def _no_rules(seen: Checked) -> Iterator[Notice]:
    if seen.config.allowed is None:
        yield Notice(
            "no_rules",
            f"no [{seen.config.table}.allowed] table: only cycles are checked; "
            "run `archview init` to write one",
        )


def _unknown(key: str, name: str, what: str) -> Notice:
    return Notice("unknown_component", f"{key} names {name!r}, which {what}")


def _unknown_in_allowed(seen: Checked) -> Iterator[Notice]:
    """`allowed` is consulted only for imports between components, so an outside name or
    "*" there is a rule that can never fire: unknown here, though `forbidden` may name it."""
    for component, names in grants(seen.config.allowed):
        for name in (component, *names):
            if name not in seen.present and not seen.names.qualified(name):
                key = f"[{seen.config.table}.allowed.{component}]"
                yield _unknown(key, name, _no_modules(name, seen.left))


def _no_modules(name: str, left: dict[str, Leftover]) -> str:
    if name not in left:
        return "has no modules"
    what = init_only(left[name].packages)
    return f"is {what}; it needs no rule while it imports nothing and nothing imports it"


def _unknown_in_externals(seen: Checked) -> Iterator[Notice]:
    for component, names in grants(seen.config.externals):
        key = f"[{seen.config.table}.externals.{component}]"
        if component not in seen.present:
            yield _unknown(key, component, "has no modules")
        for name in names:
            if name not in seen.external:
                yield _unknown(key, name, "nothing imports")


def _unknown_in_forbidden(seen: Checked) -> Iterator[Notice]:
    """A literal `forbidden` rule whose *target* is absent from the graph is the ban
    working: the name is missing precisely because nobody imports it (issue #5). Warning
    there trains people to ignore warnings. The *source* is different - a `from` that names
    nothing can never fire, so it is still a typo. Rules derived from `layers`/`independent`
    name components on both sides, so both still warn."""
    known = {*seen.present, *seen.external, ALL_COMPONENTS}
    known |= set(seen.chained) - index_of(seen.whole).external
    for f in seen.config.all_forbidden():
        for name in (f.source,) if f.origin == "forbidden" else (f.source, f.target):
            if name not in known and not seen.names.qualified(name):
                yield _unknown(f"[{seen.config.table}.{f.origin}]", name, "has no modules")


def _partial_externals(seen: Checked) -> Iterator[Notice]:
    """`[table.externals]` reads as a fence but is an opt-in allow-list: a component
    that is not a key is unconstrained. Flag this only for a package the table already
    names - so a repo with thirty third-party dependencies and two constrained
    components gets at most two lines, not thirty (issue #5). A component that is a
    key but omits the package is already constrained and fails properly; it is not
    this notice's business.

    One notice per *package*, not per (key, package) pair: two keys granting the same
    package used to repeat the same unconstrained-importer list verbatim, once per
    key. Repetitive warnings train people to ignore warnings, which is the failure
    this notice exists to fix - so the notice names every granting key once.

    Silent under `externals_undeclared = "error"`: closed mode already fails every
    unconstrained importer this notice would name, as `undeclared_externals`, and the
    notice's own last sentence ("only components named in [table.externals] are
    checked") is exactly what closed mode stops being true. The table cannot be
    partial when it is closed.
    """
    if seen.config.externals_undeclared == "error":
        return
    given = grants(seen.config.externals)
    declared = {component for component, _ in given}
    granting = _by_package((component, name) for component, names in given for name in names)
    importing = _by_package(seen.edges.outside)
    for package, keys in sorted(granting.items()):
        if unconstrained := sorted(importing.get(package, set()) - declared):
            yield _partial(seen.config.table, sorted(keys), package, unconstrained)


def _by_package(pairs: Iterable[Pair]) -> dict[str, set[str]]:
    """(component, package) pairs as the components of each package."""
    grouped: dict[str, set[str]] = defaultdict(set)
    for component, package in pairs:
        grouped[package].add(component)
    return grouped


def _partial(table: str, keys: list[str], package: str, unconstrained: list[str]) -> Notice:
    grantors = and_join(keys)
    who = and_join(unconstrained)
    plural = len(unconstrained) > 1
    verb, be = ("also import", "are") if plural else ("also imports", "is")
    return Notice(
        "partial_externals",
        f"[{table}.externals] allows {package} for {grantors}, but {who} {verb} it and {be} "
        f"unconstrained; only components named in [{table}.externals] are checked",
    )


def _stray_reasons(seen: Checked) -> Iterator[Notice]:
    """`[change_reason]` keys no problem of this rules file can name: a typo, or a part
    deeper than a problem shows one, such as the root file explaining a nested scope."""
    known = {*seen.present, *seen.external, *seen.chained}
    used = rule_names(seen.config)
    key = f"[{seen.config.table}.change_reason]"
    for name in sorted(seen.config.change_reason.keys() - known):
        if not places(name, seen.names, seen.model, seen.components):
            yield _unknown(key, name, "is no component here and no package imported from outside")
        elif name != part(name) and name not in used:
            yield _unknown(
                key,
                name,
                "no problem here can name: a part shows as its component and one part below it "
                f"({part(name)!r}); explain what lies deeper in a rules file closer to it",
            )


def _missing_reasons(seen: Checked) -> Iterator[Notice]:
    reasons = seen.config.change_reason
    missing = [c for c in seen.present if c not in reasons]
    if reasons and missing:
        yield no_change_reason(missing, len(seen.present))


def no_change_reason(missing: list[str], total: int, noun: str = "component") -> Notice:
    """The components (or a workspace's packages) a rules file with `[change_reason]`
    leaves without one: shown, never failing, since a reason to change is optional."""
    verb = "has" if len(missing) == 1 else "have"
    return Notice(
        "no_change_reason",
        f"{len(missing)} of {total} {noun}s {verb} no change_reason: {', '.join(missing)}",
    )


def _public_ignored(seen: Checked) -> Iterator[Notice]:
    if seen.config.public is not None and not seen.in_workspace:
        yield Notice(
            "public_ignored",
            f"[{seen.config.table}] public only constrains imports from other packages in a "
            "workspace; it has no effect here",
        )


def _unused_exceptions(seen: Checked) -> Iterator[Notice]:
    for index, e in enumerate(seen.config.exceptions):
        if index not in seen.edges.exceptions_used:
            yield Notice("unused_exception", _unused_exception_message(e))


def _unused_exception_message(e: Exemption) -> str:
    """An exception `kind` narrows on purpose - it excluding every import between
    the pair is the feature working, not the exception going stale. Telling the
    user to "remove it" is only right for `kind is None`; a narrowed exception gets
    its own wording so the report does not steer someone into undoing the very
    narrowing they asked for (Fix 5, review)."""
    if e.kind is None:
        return f"exception {e.importer} -> {e.imported} matches no import; remove it"
    readable = e.kind.replace("_", "-")
    return (
        f"exception {e.importer} -> {e.imported} matches no {e.kind} import; "
        f"the pair is imported, but not {readable}"
    )


def _unmatched_patterns(seen: Checked) -> Iterator[Notice]:
    table, scope = seen.config.table, seen.config.scope
    where = f" below {scope}" if scope else ""
    for name, pattern in seen.components.unmatched_patterns(n.id for n in seen.model.nodes):
        yield Notice(
            "unmatched_pattern",
            f"[{table}.components.{name}] pattern {pattern!r} matches no module{where}",
        )


def unchecked(w: ExtractionWarning) -> Notice:
    """What the extractor could not follow or read, as a line of the report."""
    where = f"{w.file}:{w.line} {w.text}".rstrip()
    label = WARNING_LABELS.get(w.kind, w.kind.replace("_", " "))
    target = f" ({w.target})" if w.target else ""
    what = ", so its imports are" if w.kind == UNREADABLE_FILE else " is"
    return Notice(w.kind, f"{where}: {label}{target}{what} not checked")
