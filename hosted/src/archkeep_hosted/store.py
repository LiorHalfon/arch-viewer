"""Saved maps and counts on disk: `<owner>/<name>/repo.json` and one gzipped map per package."""

import contextlib
import json
import logging
import os
import shutil
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from archkeep_hosted.names import Ask, Repo, parse_repo

log = logging.getLogger(__name__)

# 2: `archkeep` in place of `archview`, the field for the version. 3: badges say archkeep.dev.
FORMAT = 3
_COUNTS = "counts.json"
_MOVED = "moved.json"  # in the folder of a repo's old name: the new one, and when GitHub said so
_DAY = 86_400.0


@dataclass(frozen=True, slots=True)
class Saved:
    repo: Repo
    package: str
    commit: str
    archkeep: str  # the version that made it
    format: int
    made: float  # seconds since 1970
    checked: float  # last compared with GitHub
    boxes: int
    dependencies: int
    packages: tuple[str, ...]  # every package in the repo, for the header's menu


class Store:
    """Every change takes one lock, since jobs and requests run in several threads."""

    def __init__(
        self,
        root: Path,
        limit: int = 5_000_000_000,
        clock: Callable[[], float] = time.time,
    ):
        self._root = root
        self._limit = limit
        self._clock = clock
        self._lock = threading.RLock()
        self._warned = False

    @property
    def limit(self) -> int:
        return self._limit

    def find(self, ask: Ask) -> Saved | None:
        """The saved map, whatever the letter case; None when there is none to show."""
        with self._lock:
            data = self._read(ask.repo)
            return _saved(data, ask.package) if data else None

    def path(self, saved: Saved) -> Path:
        return self._folder(saved.repo) / _file_name(saved.package)

    def put(self, saved: Saved, data: bytes, default: bool) -> None:
        with self._lock:
            folder = self._folder(saved.repo)
            folder.mkdir(parents=True, exist_ok=True)
            _write(folder / _file_name(saved.package), data)
            self._delete_move(folder / _MOVED)  # a repo lives here, so the name leads nowhere
            info = self._read(saved.repo) or _fresh(saved.repo)
            info["owner"], info["name"] = saved.repo.owner, saved.repo.name
            key = saved.package.lower()
            info["packages"][key] = _fields(saved)
            if default or not info["default"]:
                info["default"] = key
            self._write_info(saved.repo, info)
            self._evict(saved.repo)

    def checked(self, saved: Saved) -> Saved:
        """The map as compared with GitHub just now."""
        with self._lock:
            now = replace(saved, checked=self._clock())
            info = self._read(saved.repo)
            if info and saved.package.lower() in info["packages"]:
                info["packages"][saved.package.lower()]["checked"] = now.checked
                self._write_info(saved.repo, info)
            return now

    def opened(self, repo: Repo) -> None:
        """Count a page open. A disk that will not write must not stop the page: the failure
        is logged once, without the name."""
        try:
            with self._lock:
                info = self._read(repo) or _fresh(repo)
                info["opens"] += 1
                info["last_opened"] = self._clock()
                self._write_info(repo, info)
        except OSError as error:
            if not self._warned:
                self._warned = True
                log.warning("a page open could not be counted: %s", error.strerror or "disk error")

    def count(self, repo: Repo | None, outcome: str) -> None:
        """Count an outcome. With no repo, only the outcome is kept, never a name."""
        with self._lock:
            if repo is None:
                counts = _load(self._root / _COUNTS)
                counts = counts if isinstance(counts, dict) else {}
                counts[outcome] = counts.get(outcome, 0) + 1
                self._root.mkdir(parents=True, exist_ok=True)
                _write(self._root / _COUNTS, json.dumps(counts, sort_keys=True).encode())
                return
            info = self._read(repo) or _fresh(repo)
            info["last_outcome"] = outcome
            self._write_info(repo, info)

    def rename(self, old: Repo, new: Repo) -> None:
        """GitHub moved the repo: keep its maps and counts under the new name."""
        with self._lock:
            info = self._read(old)
            if info is None:
                return
            if old.key != new.key and not info["packages"] and self._read(new):
                self._remove_folder(self._folder(old))  # nothing worth replacing the new one for
                return
            info["owner"], info["name"] = new.owner, new.name
            if old.key != new.key:
                self._move(old, new)
            self._write_info(new, info)  # stopped before this, the folder still has the right name

    def point(self, old: Repo, new: Repo) -> None:
        """Remember for a day that `old` leads to `new`. A disk that will not write only means
        that the old name is asked for again."""
        if old.key == new.key:
            return
        with self._lock, contextlib.suppress(OSError):
            self._forget_moves()
            self._delete_move(self._folder(new) / _MOVED)  # it moved back: no loop
            folder = self._folder(old)
            folder.mkdir(parents=True, exist_ok=True)
            data = {"owner": new.owner, "name": new.name, "at": self._clock()}
            _write(folder / _MOVED, json.dumps(data, sort_keys=True).encode())

    def moved(self, repo: Repo) -> Repo | None:
        """Where an old name led, if GitHub said so within a day. Not for longer: someone
        may have made a new repo at the old name since."""
        target = self._leads_to(self._folder(repo) / _MOVED)
        return target if target is not None and target.key != repo.key else None

    def drop(self, repo: Repo) -> None:
        """Forget a repo GitHub no longer shows. It may be private now, so its name goes too."""
        with self._lock:
            self._remove_folder(self._folder(repo))
            self._forget_moves(repo)

    def summary(self) -> dict[str, Any]:
        with self._lock:
            infos = self._infos()
            opened = [info for info in infos if info["opens"] > 0 or info["last_outcome"]]
            with_map = [info for info in opened if _drawn(info)]
            share = round(len(with_map) / len(opened), 2) if opened else 0
            return {
                "opened": len(opened),
                "reasons": self._reasons(opened),
                "repos": len(infos),
                "share_with_map": share,
                "with_map": len(with_map),
            }

    def _reasons(self, opened: list[dict[str, Any]]) -> dict[str, int]:
        """Why tried repos have no map, from their last outcome and the anonymous counts."""
        counts = _load(self._root / _COUNTS)
        reasons: dict[str, int] = dict(counts) if isinstance(counts, dict) else {}
        for info in opened:
            if not _drawn(info) and info["last_outcome"]:
                reasons[info["last_outcome"]] = reasons.get(info["last_outcome"], 0) + 1
        return dict(sorted(reasons.items()))

    def _folder(self, repo: Repo) -> Path:
        return self._root / repo.owner.lower() / repo.name.lower()

    def _read(self, repo: Repo) -> dict[str, Any] | None:
        return _info(self._folder(repo) / "repo.json")

    def _write_info(self, repo: Repo, info: dict[str, Any]) -> None:
        folder = self._folder(repo)
        folder.mkdir(parents=True, exist_ok=True)
        _write(folder / "repo.json", json.dumps(info, sort_keys=True).encode())

    def _infos(self) -> list[dict[str, Any]]:
        files = sorted(self._root.glob("*/*/repo.json"))
        return [info for info in map(_info, files) if info]

    def _leads_to(self, file: Path) -> Repo | None:
        data = _load(file)
        try:
            fresh = 0 <= self._clock() - data["at"] <= _DAY
            return parse_repo(data["owner"], data["name"]) if fresh else None
        except (TypeError, KeyError, AttributeError, OverflowError):  # not what we wrote
            return None

    def _forget_moves(self, gone: Repo | None = None) -> None:
        """Delete the old names past their day, and those that lead to `gone`, by any steps."""
        moves = {}
        for file in sorted(self._root.glob(f"*/*/{_MOVED}")):
            target = self._leads_to(file)
            if target is None:
                self._delete_move(file)
            else:
                moves[file] = target.key
        names = [gone.key] if gone else []
        for name in names:  # it grows: an old name may itself be where an older one leads
            for file in [file for file, key in moves.items() if key == name]:
                del moves[file]
                self._delete_move(file)
                names.append(f"{file.parent.parent.name}/{file.parent.name}")

    def _delete_move(self, file: Path) -> None:
        with contextlib.suppress(OSError):
            file.unlink(missing_ok=True)
            self._remove_folder(file.parent, only_if_empty=True)
            self._remove_folder(file.parent.parent, only_if_empty=True)

    def _move(self, old: Repo, new: Repo) -> None:
        target = self._folder(new)
        self._remove_folder(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        os.replace(self._folder(old), target)
        self._delete_move(target / _MOVED)
        self._remove_folder(self._folder(old).parent, only_if_empty=True)

    def _remove_folder(self, folder: Path, only_if_empty: bool = False) -> None:
        if only_if_empty:
            if folder.is_dir() and not any(folder.iterdir()):
                folder.rmdir()
            return
        shutil.rmtree(folder, ignore_errors=True)
        self._remove_folder(folder.parent, only_if_empty=True)

    def _evict(self, keep: Repo) -> None:
        """Delete the maps of the repos opened longest ago, until the maps fit the limit."""
        total = sum(file.stat().st_size for file in self._root.glob("*/*/*.json.gz"))
        for info in sorted(self._infos(), key=lambda info: (info["last_opened"], info["owner"])):
            if total <= self._limit:
                return
            repo = Repo(info["owner"], info["name"])
            if repo.key != keep.key and info["packages"]:
                total -= self._delete_maps(repo, info)

    def _delete_maps(self, repo: Repo, info: dict[str, Any]) -> int:
        freed = 0
        for key in info["packages"]:
            file = self._folder(repo) / _file_name(key)
            freed += file.stat().st_size if file.exists() else 0
            file.unlink(missing_ok=True)
        info["packages"], info["default"] = {}, None
        self._write_info(repo, info)
        return freed


def _drawn(info: dict[str, Any]) -> bool:
    """A repo with a map, or one that drew and lost its map to the limit."""
    return bool(info["packages"]) or info["last_outcome"] == "map"


def _file_name(package: str) -> str:
    return package.lower().replace("/", "%2F") + ".json.gz"


def _fresh(repo: Repo) -> dict[str, Any]:
    return {
        "owner": repo.owner,
        "name": repo.name,
        "default": None,
        "opens": 0,
        "last_opened": 0.0,
        "last_outcome": None,
        "packages": {},
    }


def _fields(saved: Saved) -> dict[str, Any]:
    fields = asdict(saved)
    del fields["repo"]
    return fields


def _load(path: Path) -> Any:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def _info(path: Path) -> dict[str, Any] | None:
    """What repo.json holds, with the fields a repo that has no map may lack filled in. The
    folder says whose it is: a rename that stopped halfway leaves another name in the file."""
    data = _load(path)
    if not isinstance(data, dict):
        return None
    for key, value in _fresh(Repo("", "")).items():
        data.setdefault(key, value)
    if not _typed(data):
        return None
    owner, name = path.parts[-3:-1]
    if (data["owner"].lower(), data["name"].lower()) != (owner, name):
        data["owner"], data["name"] = owner, name
    return data


def _typed(data: dict[str, Any]) -> bool:
    optional = (data["default"], data["last_outcome"])
    return (
        all(text is None or isinstance(text, str) for text in optional)
        and isinstance(data["packages"], dict)
        and _named(data)
    )


def _named(data: dict[str, Any]) -> bool:
    names = (data["owner"], data["name"])
    numbers = (data["opens"], data["last_opened"])
    return all(isinstance(name, str) and name for name in names) and all(
        isinstance(number, (int, float)) for number in numbers
    )


def _saved(info: dict[str, Any], package: str | None) -> Saved | None:
    """The map of that package, or of the default one; None if it is not whole."""
    key = info["default"] if package is None else package.lower()
    fields = info["packages"].get(key)
    try:
        saved = Saved(Repo(info["owner"], info["name"]), **fields)
        return replace(saved, packages=tuple(saved.packages)) if saved.format == FORMAT else None
    except (TypeError, AttributeError):  # a field is missing, or the entry is not a mapping
        return None


def _write(path: Path, data: bytes) -> None:
    """Write beside the final name, then move into place, so a reader never sees half."""
    handle, temp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(data)
        os.replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise
