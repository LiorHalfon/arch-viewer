"""From a repo to a saved map: facts, download, unpack, choose a package, bake, save."""

import logging
import tempfile
import time
from collections.abc import Callable, Iterable, Iterator
from contextlib import closing
from importlib.metadata import version
from pathlib import Path

from archview_hosted.bake import bake
from archview_hosted.github import Facts, GitHub
from archview_hosted.names import Ask, Repo
from archview_hosted.outcomes import NoMap, Say
from archview_hosted.packages import Found, choose, find
from archview_hosted.store import FORMAT, Saved, Store
from archview_hosted.unpack import unpack

log = logging.getLogger(__name__)

_SCRIPT_LANGUAGES = ("TypeScript", "JavaScript")
_NAMELESS = ("not_found", "blocked")  # a log line for these must never hold a name


def archview_version() -> str:
    return version("arch-viewer")


class Drawer:
    """Runs in worker threads. Raises NoMap for a repo that gets no map."""

    def __init__(
        self,
        github: GitHub,
        store: Store,
        *,
        blocked: frozenset[str],
        about: Callable[[Repo], str],
        deadline: float = 120.0,
        clock: Callable[[], float] = time.monotonic,
    ):
        self._github = github
        self._store = store
        self._blocked = blocked
        self._about = about
        self._deadline = deadline
        self._clock = clock

    def __call__(self, ask: Ask, say: Say) -> Saved:
        facts = self._facts(ask)
        try:
            saved = self._saved(ask, facts, say)
        except NoMap as no_map:
            self._lost(facts.repo, no_map.case)
            no_map.commit = no_map.commit or facts.commit  # for the report link
            raise
        except Exception as error:
            self._lost(facts.repo, "failed")
            log.exception("a job failed")  # the NoMap that replaces it carries no trace
            raise NoMap("failed", commit=facts.commit) from error
        self._store.count(facts.repo, "map")
        self._store.point(ask.repo, facts.repo)  # only now: before, a reload joins this job
        return saved

    def _facts(self, ask: Ask) -> Facts:
        """What GitHub says, for a repo that may be drawn; anything else raises NoMap."""
        try:
            facts = self._github.facts(ask.repo)
        except NoMap as no_map:
            if no_map.case == "not_found":
                self._store.drop(ask.repo)
            self._lost(None, no_map.case)
            raise
        if self._blocked & {ask.repo.key, facts.repo.key}:
            self._lost(None, "blocked")
            raise NoMap("blocked")
        return facts

    def _lost(self, repo: Repo | None, case: str) -> None:
        self._store.count(repo, case)
        named = repo is not None and case not in _NAMELESS
        log.info("%s: %s", repo if named else "-", case)

    def _saved(self, ask: Ask, facts: Facts, say: Say) -> Saved:
        say("found", None)
        if ask.repo != facts.repo:
            self._store.rename(ask.repo, facts.repo)
        saved = self._store.find(Ask(facts.repo, ask.package))
        if saved and saved.commit == facts.commit and saved.archview == archview_version():
            return self._store.checked(saved)
        with tempfile.TemporaryDirectory() as folder:
            return self._make(ask, facts, Path(folder), say)

    def _make(self, ask: Ask, facts: Facts, root: Path, say: Say) -> Saved:
        with closing(self._github.archive(facts)) as chunks:
            unpacked = unpack(self._on_time(chunks), root)
        say("downloaded", unpacked.files)
        found = find(root, facts.language == "Python")
        chosen = _choose(found, facts, ask.package)
        say("drawing", chosen.files)
        made = bake(
            root,
            chosen.path,
            facts.repo,
            facts.commit,
            about=self._about(facts.repo),
            oversized=unpacked.oversized,
        )
        now = time.time()
        saved = Saved(
            facts.repo,
            chosen.path,
            facts.commit,
            archview_version(),
            FORMAT,
            now,
            now,
            made.boxes,
            made.dependencies,
            tuple(package.path for package in found),
        )
        self._store.put(saved, made.data, default=ask.package is None)
        return saved

    def _on_time(self, chunks: Iterable[bytes]) -> Iterator[bytes]:
        """The chunks, until the deadline for download and unpack together has passed."""
        started = self._clock()
        for chunk in chunks:
            if self._clock() - started > self._deadline:
                raise NoMap("github")
            yield chunk


def _choose(found: list[Found], facts: Facts, asked: str | None) -> Found:
    if found:
        return choose(found, facts.repo.name, asked)
    if facts.language in _SCRIPT_LANGUAGES:
        raise NoMap("typescript")
    if facts.language and facts.language != "Python":
        raise NoMap("language", language=facts.language)
    return choose(found, facts.repo.name, asked)  # raises no_package
