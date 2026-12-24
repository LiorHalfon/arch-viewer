"""The rules as plain data: what a rules file can say (requirements C1, C2, C11).

`rules_file.py` reads a file into these. Nothing here knows about files or TOML, so what
checks the rules does not depend on how they are written down.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from itertools import chain, product

from archview.model.graph import Import
from archview.model.language import DEFAULT, LANGUAGES

ALL = "all"
ALL_COMPONENTS = "*"


class ConfigError(Exception):
    """The rules file cannot be used as written."""


@dataclass(frozen=True, slots=True)
class Forbidden:
    """`source` must not import `target`. `origin` names the table that said so. With
    `indirect`, no import of `source` may lead to `target` through other code either
    (ADR 0035)."""

    source: str
    target: str
    origin: str = "forbidden"
    indirect: bool = False


@dataclass(frozen=True, slots=True)
class MetricRules:
    """Optional thresholds on component metrics (requirement C9)."""

    threshold: float = 0.3
    fail_on_zones: tuple[str, ...] = ()
    ignore: tuple[str, ...] = ()


EXCEPTION_KINDS: Mapping[str, Callable[[Import], bool]] = {"type_only": lambda i: i.type_checking}
"""One predicate per kind: the whole point is that this is the *only* place one is
written. `exemption` (edges.py) looks a kind up here rather than re-testing it with
a second, hand-written condition of its own - so a kind that parses (`_kind` in
rules_file.py accepts any key of this mapping) is, by construction, a kind the checker
can also act on. A kind added as a bare name with no predicate here - the shape a tuple
used to allow - would parse and validate while exempting nothing, silently."""


@dataclass(frozen=True, slots=True)
class Exemption:
    """One module-level import the rules tolerate, always with a reason.

    `kind` narrows what the exemption covers: absent, it exempts any import between
    `importer` and `imported`; `"type_only"` exempts only an import whose
    `type_checking` flag is set, so a value import between the same pair still fails.
    """

    importer: str
    imported: str
    reason: str
    kind: str | None = None


@dataclass(frozen=True, slots=True)
class WorkspaceRules:
    """The `[archview.workspace]` table: rules between the packages of a workspace."""

    packages: tuple[str, ...] = ()
    fail_on_violations: bool = True
    fail_on_cycles: bool = True
    allowed: dict[str, tuple[str, ...] | str] | None = None
    forbidden: tuple[Forbidden, ...] = ()
    exceptions: tuple[Exemption, ...] = ()
    baseline: str | None = None
    change_reason: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Config:
    path: str | None = None
    table: str = "archview"
    package: str | None = None
    language: str | None = None
    tsconfig: str | None = None
    source_roots: tuple[str, ...] = ()
    exclude: tuple[str, ...] = ()
    type_checking_imports: str = "include"
    fail_on_violations: bool = True
    fail_on_cycles: bool = True
    allowed: dict[str, tuple[str, ...] | str] | None = None
    externals: dict[str, tuple[str, ...] | str] | None = None
    externals_undeclared: str = "allow"
    forbidden: tuple[Forbidden, ...] = ()
    exceptions: tuple[Exemption, ...] = ()
    ignored: tuple[str, ...] = ()
    components: dict[str, tuple[str, ...]] = field(default_factory=dict)
    public: tuple[str, ...] | None = None
    layers: tuple[tuple[str, ...], ...] = ()
    independent: tuple[tuple[str, ...], ...] = ()
    metrics: MetricRules = field(default_factory=MetricRules)
    baseline: str | None = None
    workspace: WorkspaceRules | None = None
    # Each component's (or outside package's) one reason to change, as written: it
    # explains a broken rule and never allows or forbids anything (ADR 0031).
    change_reason: dict[str, str] = field(default_factory=dict)
    # The package a nested rules file holds the rules for; its module patterns are read
    # below it (issue #22). None for the root rules.
    scope: str | None = None

    def all_forbidden(self) -> tuple[Forbidden, ...]:
        """`forbidden`, plus what `layers` and `independent` imply (requirement C8)."""
        return (
            *self.forbidden,
            *_upwards(self.layers),
            *_apart(self.layers, "layers"),
            *_apart(self.independent, "independent"),
        )


def _upwards(layers: tuple[tuple[str, ...], ...]) -> Iterator[Forbidden]:
    """No layer may import one above it. They are listed top first."""
    for i, layer in enumerate(layers):
        for upper in chain.from_iterable(layers[:i]):
            yield from (Forbidden(lower, upper, "layers") for lower in layer if lower != upper)


def _apart(groups: tuple[tuple[str, ...], ...], origin: str) -> Iterator[Forbidden]:
    """No member of a group may import another."""
    for group in groups:
        yield from (Forbidden(a, b, origin) for a, b in product(group, group) if a != b)


def grants(
    table: Mapping[str, tuple[str, ...] | str] | None,
) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """Each component an `[allowed]` or `[externals]` table has, sorted, with the names it
    grants; no names for `ALL`, which is none in particular."""
    return tuple(
        (component, () if targets == ALL else tuple(targets))
        for component, targets in sorted((table or {}).items())
    )


def stdlib_names(language: str | None, tsconfig: str | None) -> frozenset[str]:
    """The standard library's names, which no rule can name. A declared `tsconfig` means
    TypeScript, which has none: "queue" is then an npm package, not Python's module."""
    if tsconfig is not None:
        return frozenset()
    return LANGUAGES[language or DEFAULT.name].stdlib


def reject_stdlib(name: str, stdlib: frozenset[str], where: str, prefix: str = "") -> None:
    if name.split(".")[0] in stdlib:
        raise ConfigError(
            f"{prefix}[{where}] names {name!r}, a stdlib module: stdlib imports are not "
            "analysed, so the rule could never fire"
        )
