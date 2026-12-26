"""Bake a package in a process of its own, within limits it cannot lift."""

import contextlib
import json
import logging
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from archview_hosted.names import Repo
from archview_hosted.outcomes import NoMap

log = logging.getLogger(__name__)

# A module constant so that a test can put a stand-in worker in its place.
COMMAND: tuple[str, ...] = (sys.executable, "-I", "-m", "archview_hosted.worker")
MAX_MAP = 10_000_000  # bytes, compressed
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")  # none of these may reach a log line
_LOGGED = 4096  # of the worker's stderr; a noisy failure must not fill memory


@dataclass(frozen=True, slots=True)
class Map:
    data: bytes  # gzipped JSON: {"about", "about_title", "about_open", "raw", "answers"}
    boxes: int  # in the top view
    dependencies: int
    files: int


def bake(
    root: Path,
    package: str,
    repo: Repo,
    commit: str,
    *,
    about: str = "",
    oversized: Sequence[str] = (),
    timeout: float = 60,
    memory: int = 1_000_000_000,
) -> Map:
    """The saved map of `package`, a path below `root`, made in a short-lived process.
    Raises NoMap("failed") when the worker fails or is too slow, NoMap("too_large")
    when the map is over the limit. The work folder never outlives the call."""
    work = Path(tempfile.mkdtemp(prefix="bake-"))
    try:
        parent, _, name = package.rpartition("/")
        shutil.copytree(root / package, work / name, symlinks=True)
        request = {
            "package": name,
            "prefix": f"{parent}/" if parent else "",
            "repo": str(repo),
            "oversized": list(oversized),
            "about": about,
            "about_title": "About this map",
            "raw": f"https://raw.githubusercontent.com/{repo}/{commit}/",
            "memory": memory,
        }
        (work / "request.json").write_text(json.dumps(request))
        _run(work, timeout)
        return _read(work)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _run(work: Path, timeout: float) -> None:
    """Run the worker with nothing of ours in its environment, then wait or kill it."""
    env = {"TMPDIR": str(work), "RAYON_NUM_THREADS": "2", "MALLOC_ARENA_MAX": "2"}
    stderr = work / "stderr.txt"
    with stderr.open("wb") as errors:
        process = subprocess.Popen(
            [*COMMAND, str(work)],
            env=env,
            cwd=work,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=errors,
            start_new_session=True,  # so that the whole group can be killed
        )
        try:
            process.wait(timeout)
        except subprocess.TimeoutExpired:
            _kill(process)
            log.warning("the worker took more than %s s", timeout)
            raise NoMap("failed") from None
    if process.returncode != 0:
        log.warning("the worker failed (%s): %s", process.returncode, _tail(stderr))
        raise NoMap("failed")


def _kill(process: subprocess.Popen[bytes]) -> None:
    with contextlib.suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGKILL)
    process.wait()


def _tail(path: Path) -> str:
    with path.open("rb") as file:
        file.seek(0, os.SEEK_END)
        file.seek(max(0, file.tell() - _LOGGED))
        text = file.read().decode(errors="replace")
    return _CONTROL.sub(" ", text)  # a repo's own output must not forge a log line


def _read(work: Path) -> Map:
    path = work / "map.json.gz"
    try:
        facts = json.loads((work / "facts.json").read_text())
        if facts.get("single_file"):
            raise NoMap("single_file", files=1)
        if path.stat().st_size > MAX_MAP:
            raise NoMap("too_large", limit="map")
        return Map(
            data=path.read_bytes(),
            boxes=facts["boxes"],
            dependencies=facts["dependencies"],
            files=facts["files"],
        )
    except (OSError, ValueError, KeyError):
        log.warning("the worker left no usable map")
        raise NoMap("failed") from None
