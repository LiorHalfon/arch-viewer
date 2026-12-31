"""The reasons a repo has no map, shared by the parts that find them and the ones that say them."""

from collections.abc import Callable
from typing import Literal

# A job's progress: "found", "downloaded", "drawing"; and a count of files, when known.
Say = Callable[[str, int | None], None]

Case = Literal[
    "not_found",
    "typescript",
    "language",
    "no_package",
    "single_file",
    "too_large",
    "failed",
    "busy",
    "hourly",
    "github",
    "blocked",
    "choose",
]

# The limit a "too_large" repo went over: its Python files (the count is in `files`), its
# folders, the bytes of its Python files, everything its archive inflates to, the
# download, or the map drawn from it.
Limit = Literal["files", "folders", "total", "expanded", "archive", "map"]


class NoMap(Exception):
    """A repo that gets no map, and why. Not an error in the service."""

    def __init__(
        self,
        case: Case,
        *,
        language: str | None = None,
        files: int | None = None,
        packages: tuple[str, ...] = (),
        commit: str | None = None,
        limit: Limit | None = None,
        minutes: int | None = None,
    ):
        # Only the case is the message: text from a repo must not reach a log by accident.
        super().__init__(case)
        self.case = case
        self.language = language
        self.files = files
        self.packages = packages
        self.commit = commit
        self.limit = limit
        self.minutes = minutes  # until an "hourly" visitor may draw again

    def __str__(self) -> str:
        return self.case
