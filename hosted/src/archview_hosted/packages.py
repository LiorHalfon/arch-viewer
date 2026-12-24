"""Find the packages in an unpacked repo and choose the one to draw."""

import keyword
import os
from dataclasses import dataclass
from pathlib import Path

from archview.extract.discover import SKIP_DIRS, find_packages
from archview_hosted.outcomes import NoMap


@dataclass(frozen=True, slots=True)
class Found:
    path: str  # from the repo's top, "/" separated: "src/uvicorn"
    files: int


def find(root: Path, mostly_python: bool) -> list[Found]:
    """The packages in the repo, most files first, then by path."""
    found = _by_init(root)
    if not found and mostly_python:
        found = _by_archview_rule(root)
    return sorted(found, key=lambda package: (-package.files, package.path))


def choose(found: list[Found], repo_name: str, asked: str | None) -> Found:
    """The package to draw, or a NoMap saying why there is none."""
    if not found:
        raise NoMap("no_package")
    picked = _pick(found, repo_name, asked)
    if picked is None:
        raise NoMap("choose", packages=tuple(package.path for package in found))
    if picked.files <= 1:
        others = tuple(package.path for package in found if package != picked)
        raise NoMap("single_file", files=picked.files, packages=others)
    return picked


def _pick(found: list[Found], repo_name: str, asked: str | None) -> Found | None:
    """The package asked for, else the only one, else the largest named like the repo."""
    if asked is not None:
        return next((package for package in found if package.path == asked), None)
    if len(found) == 1:
        return found[0]
    return next((package for package in found if _same_name(package.path, repo_name)), None)


def _same_name(path: str, repo_name: str) -> bool:
    return _normal(path.rsplit("/", 1)[-1]) == _normal(repo_name)


def _normal(name: str) -> str:
    """A name as a repo and its package can both spell it: pytest's code is in _pytest."""
    return name.lower().replace("-", "_").lstrip("_")


def _importable(name: str) -> bool:
    return name.isidentifier() and not keyword.iskeyword(name)


def _skipped(name: str) -> bool:
    return name in SKIP_DIRS or name.startswith(".") or "{{" in name


def _by_init(root: Path) -> list[Found]:
    """Rule 1: a folder with `__init__.py` is a package, and nothing below it is looked at.

    The top folder is never one. A private folder (`_pytest`) can be a package, but is not
    walked into otherwise: `_vendor` holds someone else's code. A walk with a stack, not
    recursion, as folders nest deep."""
    found: list[Found] = []
    pending = [root]
    while pending:
        folder = pending.pop()
        for entry in sorted(os.scandir(folder), key=lambda e: e.name):
            if not entry.is_dir(follow_symlinks=False) or _skipped(entry.name):
                continue
            path = Path(entry.path)
            if _importable(entry.name) and (path / "__init__.py").is_file():
                found.append(_found(root, path))
            elif not entry.name.startswith("_"):
                pending.append(path)
    return found


def _by_archview_rule(root: Path) -> list[Found]:
    """Rule 2: the rule archview's command line uses for packages without `__init__.py`."""
    return [
        _found(root, base / name) for name, base in find_packages(root).items() if _importable(name)
    ]


def _found(root: Path, folder: Path) -> Found:
    count = sum(
        name.endswith(".py") for _, _, names in os.walk(folder, followlinks=False) for name in names
    )
    return Found(folder.relative_to(root).as_posix(), count)
