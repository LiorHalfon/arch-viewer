"""What an extractor is: the one function a language needs to be read (ADR 0047)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from archview.model.graph import Model


@dataclass(frozen=True, slots=True)
class Source:
    """What to read: a repo, and what the rules file and the flags say about it."""

    repo: Path
    package: str | None = None  # the one asked for; None leaves it to the extractor
    source_roots: tuple[str, ...] = ()  # relative to the repo
    tsconfig: str | None = None  # TypeScript's alone


@dataclass(frozen=True, slots=True)
class Extraction:
    """What was read. Only the model is needed; the rest has an answer when left out."""

    model: Model
    source_root: Path | None = None  # the folder module names start at; None is the repo
    # What else sibling packages may import it by, such as npm's name for it.
    known_as: frozenset[str] = frozenset()
    # The `source_roots` that gave no code. None when the model's files can tell: a root
    # that no file lies under.
    empty_roots: tuple[str, ...] | None = None


class Extractor(Protocol):
    """Reads a code base without running it. When it cannot, it raises an
    `ExtractionError` whose message is one sentence for the user.

    The model's `language` is the name in `LANGUAGES`. Its imports have `resolved` set to
    the file they reach, relative to the repo, when they leave the project: that is how a
    workspace finds the component of a sibling package that an import reaches."""

    def __call__(self, source: Source, /) -> Extraction: ...
