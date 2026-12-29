"""The queue: shares one job between visitors, limits the work, remembers the result."""

import logging
import math
import queue
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from archview_hosted.names import Ask
from archview_hosted.outcomes import NoMap, Say
from archview_hosted.store import Saved

log = logging.getLogger(__name__)

_HOUR = 3600.0
_RESTART = ("github", "busy", "failed")  # a result worth asking for again


@dataclass(frozen=True, slots=True)
class Status:
    """ "ready" holds a map; "none" holds the reason there is none, a refusal too."""

    state: Literal["waiting", "working", "ready", "none"]
    step: str | None = None
    files: int | None = None
    saved: Saved | None = None
    problem: NoMap | None = None


@dataclass(slots=True)
class _Job:
    ask: Ask
    state: Literal["waiting", "working", "ready", "none"] = "waiting"
    step: str | None = None
    files: int | None = None
    saved: Saved | None = None
    problem: NoMap | None = None
    finished: float = 0.0

    def done(self) -> bool:
        return self.state in ("ready", "none")

    def status(self) -> Status:
        return Status(self.state, self.step, self.files, self.saved, self.problem)


Key = tuple[str, str | None]
_BUSY = Status("none", problem=NoMap("busy"))


def _key(ask: Ask) -> Key:
    return ask.repo.key, ask.package


class Jobs:
    """Workers are daemon threads: they end with the process. One lock guards all state."""

    def __init__(
        self,
        draw: Callable[[Ask, Say], Saved],
        *,
        workers: int = 2,
        waiting: int = 20,
        per_hour: int = 10,
        remember: float = 600,
        clock: Callable[[], float] = time.monotonic,
        present: Callable[[Saved], bool] = lambda saved: True,
    ):
        self._draw = draw
        self._room = waiting
        self._per_hour = per_hour
        self._remember = remember
        self._clock = clock
        self._present = present
        self._lock = threading.Lock()
        self._jobs: dict[Key, _Job] = {}
        self._visitors: dict[str, deque[float]] = {}
        self._waiting = 0
        self._queue: queue.SimpleQueue[_Job] = queue.SimpleQueue()
        for number in range(workers):
            threading.Thread(target=self._work, name=f"jobs-{number}", daemon=True).start()

    def ask(self, ask: Ask, visitor: str, check: bool = False) -> Status:
        with self._lock:
            now = self._clock()
            self._forget(now)
            job = self._jobs.get(_key(ask))
            if job is not None and self._keeps(job):
                return job.status()
            self._jobs.pop(_key(ask), None)  # forgotten, whether or not we start over
            if not check and (minutes := self._wait(visitor, now)):
                return Status("none", problem=NoMap("hourly", minutes=minutes))
            if self._waiting >= self._room:
                return _BUSY
            if not check:
                self._visitors.setdefault(visitor, deque()).append(now)
            return self._start(ask)

    def status(self, ask: Ask) -> Status | None:
        with self._lock:
            self._forget(self._clock())
            job = self._jobs.get(_key(ask))
            if job is None or (job.state == "ready" and not self._keeps(job)):
                return None
            return job.status()

    def _keeps(self, job: _Job) -> bool:
        """Whether asking again joins this job or its result, rather than starting over."""
        if not job.done():
            return True
        if job.problem is not None:
            return job.problem.case not in _RESTART
        return job.saved is not None and self._present(job.saved)

    def _start(self, ask: Ask) -> Status:
        job = _Job(ask)
        self._jobs[_key(ask)] = job
        self._waiting += 1
        self._queue.put(job)
        return job.status()

    def _wait(self, visitor: str, now: float) -> int:
        """The minutes until this visitor may draw a new map: 0 for now."""
        times = self._visitors.get(visitor)
        if times is None or len(times) < self._per_hour:
            return 0
        return math.ceil((_HOUR - (now - times[0])) / 60)

    def _forget(self, now: float) -> None:
        for key, job in list(self._jobs.items()):
            if job.done() and now - job.finished > self._remember:
                del self._jobs[key]
        for visitor, times in list(self._visitors.items()):
            while times and now - times[0] >= _HOUR:
                times.popleft()
            if not times:
                del self._visitors[visitor]

    def _work(self) -> None:
        while True:
            job = self._queue.get()
            with self._lock:
                job.state = "working"
                self._waiting -= 1
            saved, problem = self._run(job)
            with self._lock:
                job.saved, job.problem = saved, problem
                job.state = "none" if problem is not None else "ready"
                job.finished = self._clock()

    def _run(self, job: _Job) -> tuple[Saved | None, NoMap | None]:
        def say(step: str, files: int | None = None) -> None:
            with self._lock:
                job.step, job.files = step, files

        try:
            return self._draw(job.ask, say), None
        except NoMap as no_map:
            return None, no_map
        except Exception:
            # No repo name here: the drawer logs names under its own rules.
            log.exception("a job failed")
            return None, NoMap("failed")
