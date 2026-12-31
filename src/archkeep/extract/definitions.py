"""Which definitions count towards abstractness, in any language (A9, ADR 0048).

A reader notes the definitions at the top of each file (`facts.py` for Python,
`typescript.mjs` for TypeScript). Here the ones that do nothing are left out: exceptions,
and data without a method. Either can be inherited from another file, so a base is followed
through the imports, which grimp or tsc has already resolved.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from archkeep.model.graph import Import

ERROR_ENDINGS = ("Error", "Exception")  # what an outside base that is an exception is called


@dataclass(frozen=True, slots=True)
class Definition:
    """A class, interface or function at the top of a file, as its reader saw it."""

    name: str
    public: bool = True
    abstract: bool = False
    data: bool = False  # its own code says it only holds values: a dataclass, an enum
    behaves: bool = False  # it has a public method or property of its own
    bases: tuple[str, ...] = ()  # as written: `Base`, `models.Base`


@dataclass(frozen=True, slots=True)
class Names:
    """What the names in one file stand for: its definitions, and what its imports bring."""

    definitions: tuple[Definition, ...] = ()
    # The name here -> each name it has where it comes from, and the import's line. An
    # import of every name there is under `*`.
    imported: Mapping[str, tuple[tuple[str, int], ...]] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Known:
    """What a language says about a base that the project does not define."""

    errors: frozenset[str] = frozenset()  # besides those with one of the ERROR_ENDINGS
    data: frozenset[str] = frozenset()
    unknown_behaves: bool = False  # whether to expect methods in one that is neither


@dataclass(frozen=True, slots=True)
class Counts:
    """How many definitions of a file count, and how many of those are abstract."""

    definitions: int = 0
    abstractions: int = 0


@dataclass(frozen=True, slots=True)
class _Kind:
    """What a definition is once its bases are known."""

    error: bool = False
    data: bool = False
    behaves: bool = False

    @property
    def left_out(self) -> bool:
        return self.error or (self.data and not self.behaves)


def _with_bases(d: Definition, bases: list[_Kind]) -> _Kind:
    return _Kind(
        error=any(b.error for b in bases),
        data=d.data or (not d.abstract and any(b.data for b in bases)),
        behaves=d.behaves or any(b.behaves for b in bases),
    )


Place = tuple[str, str]  # a module, and a name in it


def count(files: Mapping[str, Names], imports: Iterable[Import], known: Known) -> dict[str, Counts]:
    """The definitions that count in each of `files`, by module. `imports` are the
    project's, and say which module an import's line reaches."""
    project = _Project(files, imports, known)
    return {module: project.counts(module) for module in files}


class _Project:
    def __init__(self, files: Mapping[str, Names], imports: Iterable[Import], known: Known):
        self.files = files
        self.known = known
        self.reached: dict[tuple[str, int], set[str]] = defaultdict(set)
        for i in imports:
            self.reached[i.importer, i.line].add(i.imported)

    def counts(self, module: str) -> Counts:
        """A name written several times, as overloads or under an `if`, counts once, and it
        is abstract only when every version that counts is."""
        found: dict[str, bool] = {}
        for d in self.files[module].definitions:
            if d.public and not self._kind(module, d).left_out:
                found[d.name] = d.abstract and found.get(d.name, True)
        return Counts(len(found), sum(found.values()))

    def _kind(self, module: str, d: Definition, below: frozenset[Place] = frozenset()) -> _Kind:
        """`below` are the classes this one is a base of: one that comes round again, such
        as `class Order(Order)`, adds nothing."""
        if (module, d.name) in below:
            return _Kind()
        below |= {(module, d.name)}
        return _with_bases(d, [k for base in d.bases for k in self._base(module, base, below)])

    def _base(self, module: str, name: str, below: frozenset[Place]) -> list[_Kind]:
        found = self._defined(module, name)
        if found:
            return [self._kind(where, d, below) for where, d in found]
        return [self._outside(self._own_name(module, name))]

    def _outside(self, name: str) -> _Kind:
        error = name in self.known.errors or name.endswith(ERROR_ENDINGS)
        data = name in self.known.data
        return _Kind(error, data, self.known.unknown_behaves and not error and not data)

    def _own_name(self, module: str, name: str) -> str:
        """What an outside name is called at home: `BaseModel` for `pydantic.BaseModel`, and
        for `BM` after `from pydantic import BaseModel as BM`."""
        origins = self.files[module].imported.get(name)
        return origins[0][0] if origins else name.rpartition(".")[2]

    def _defined(
        self, module: str, name: str, seen: frozenset[Place] = frozenset()
    ) -> list[tuple[str, Definition]]:
        """Each definition that `name` stands for in `module`, with the module that has it.
        None when it comes from outside the project."""
        if module not in self.files or (module, name) in seen:
            return []
        seen |= {(module, name)}
        own = [(module, d) for d in self.files[module].definitions if d.name == name]
        return own or [
            found
            for where, there in self._origins(module, name)
            for found in self._defined(where, there, seen)
        ]

    def _origins(self, module: str, name: str) -> list[Place]:
        """Where a name that `module` does not define may come from, and its name there."""
        names = self.files[module]
        head, dot, _ = name.partition(".")
        last = name.rpartition(".")[2]
        brought = [(last if dot else there, line) for there, line in names.imported.get(head, ())]
        brought = brought or [(name, line) for _, line in names.imported.get("*", ())]
        return [
            (where, there)
            for there, line in brought
            for where in sorted(self.reached.get((module, line), ()))
        ]
