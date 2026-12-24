"""Work out which top-level packages a Python repo contains, from where, and which one to
analyse; and which package a folder belongs to, when the path given is one inside a
package (ADR 0034).

This is the only reason `archview` needs no configuration for the common case
(requirement V13); the rules file's `source_roots` overrides it.
"""

from __future__ import annotations

from pathlib import Path

from archview.extract.errors import ExtractionError, SeveralFound
from archview.model.language import markers

SKIP_DIRS = frozenset(
    {
        "alembic",
        "build",
        "dist",
        "doc",
        "docs",
        "example",
        "examples",
        "migrations",
        "node_modules",
        "scripts",
        "site-packages",
        "test",
        "testing",
        "tests",
        "venv",
    }
)

PROJECT_FILES = ("pyproject.toml", "setup.py", "setup.cfg", ".git")


def _candidates(bases: list[Path]):
    """Every directory that could hold a package, base by base, name-sorted."""
    for base in bases:
        if not base.is_dir():
            continue
        for child in sorted(base.iterdir()):
            if (
                child.is_dir()
                and child.name not in SKIP_DIRS
                and "." not in child.name  # no import can name it
                and not child.name.startswith("_")  # private, or __pycache__ (ADR 0034)
            ):
                yield base, child


def find_packages(repo: Path) -> dict[str, Path]:
    """Map each top-level package name to the directory that must be importable."""
    repo = Path(repo)
    src = repo / "src"
    if (src / "__init__.py").is_file():  # 'src' is itself the package
        return {"src": repo}

    bases = [src, repo] if src.is_dir() else [repo]
    found = _first_wins(bases, has_init)
    if not found:  # namespace packages have no __init__.py
        found = _first_wins(bases, _has_python)
    return found


def packages_in(repo: Path, source_roots: tuple[str, ...]) -> dict[str, Path]:
    """Each package below the `source_roots` with the folder it is imported from, the first
    root with a name winning; without source roots, what `find_packages` finds."""
    if not source_roots:
        return find_packages(repo)
    found: dict[str, Path] = {}
    for root in source_roots:
        base = repo / root
        for child in sorted(base.iterdir()) if base.is_dir() else ():
            if child.is_dir() and child.name not in found and _has_python(child):
                found[child.name] = base
    return found


def choose_package(
    repo: Path, source_roots: tuple[str, ...], asked: str | None
) -> tuple[str, dict[str, Path]]:
    """The package to analyse, and where each package found is imported from."""
    packages = packages_in(repo, source_roots)
    if not source_roots:
        packages |= _not_searched_for(repo, asked, packages)
    return _choose(packages, repo, asked), packages


def _not_searched_for(repo: Path, asked: str | None, found: dict[str, Path]) -> dict[str, Path]:
    """A package the search skips but `asked` names; or the repo's own folder, when it is
    a package and nothing else answers."""
    if asked in found or (asked is None and found):
        return {}
    if asked and (root := find_named(repo, asked)):
        return {asked: root}
    if asked in (None, repo.name) and _can_be_imported(repo):
        return {repo.name: repo.parent}
    return {}


def _can_be_imported(folder: Path) -> bool:
    return has_init(folder) and "." not in folder.name  # no import can name one with a dot


def _choose(packages: dict[str, Path], repo: Path, asked: str | None) -> str:
    names = ", ".join(sorted(packages)) or "none"
    if asked is not None:
        if asked not in packages:
            raise ExtractionError(f"no package {asked!r} in {repo} (found: {names})")
        return asked
    if not packages:
        others = " or ".join(markers().values())
        raise ExtractionError(
            f"no Python package (a folder with .py files) and no {others} in {repo}"
        )
    if len(packages) > 1:
        raise SeveralFound(f"several packages in {repo} ({names}); pick one with --package")
    return next(iter(packages))


def find_named(repo: Path, name: str) -> Path | None:
    """Where the package `name` is, also one `find_packages` skips: a name someone gave
    (`_pytest`, `tests`) is no guess."""
    if not name.isidentifier():
        return None
    return next((base for base in (repo / "src", repo) if _has_python(base / name)), None)


def top_package(folder: Path) -> Path | None:
    """The folder of the top-level package `folder` is in, often `folder` itself; None
    when it is not in one.

    A project's own folder with a stray `__init__.py` is not a package, though the file
    says so: its code says `import app`, not `import repo.app`."""
    top = None
    while _is_package(folder):
        top, folder = folder, folder.parent
    return top


def _is_package(folder: Path) -> bool:
    return (
        has_init(folder)
        and folder.name.isidentifier()
        and not any((folder / name).exists() for name in PROJECT_FILES)
    )


def has_init(folder: Path) -> bool:
    return (folder / "__init__.py").is_file()


def _has_python(folder: Path) -> bool:
    return any(folder.glob("*.py"))


def _first_wins(bases: list[Path], is_package) -> dict[str, Path]:
    """src/ is searched before the repo root, and the first hit for a name wins."""
    found: dict[str, Path] = {}
    for base, child in _candidates(bases):
        if child.name not in found and is_package(child):
            found[child.name] = base
    return found
