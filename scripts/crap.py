"""Hold every function to a CRAP score: complex code needs tests, and code that is too
complex needs splitting however well it is tested (ADRs 0038 and 0040).

    uv run pytest --cov && uv run scripts/crap.py

CRAP = complexity**2 * (1 - coverage)**3 + complexity, per function. For Python, radon
counts the complexity, and coverage.py the lines and branches the last test run went
through; for JavaScript, ESLint and V8 do (crap.mjs). The limit and the exceptions to it are
in pyproject.toml, under [tool.crap], with the folders that hold JavaScript. An exception
has a limit of its own and a reason, and has to go once its function no longer needs it, so
the list only gets shorter.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import coverage
from coverage.exceptions import NoDataError
from radon.visitors import ComplexityVisitor, Function

NODE_COVERAGE = ".coverage-js"  # where tests/conftest.py has Node write it


class NotMeasured(Exception):
    """What has to be run before there is anything to score."""


@dataclass(frozen=True, slots=True)
class Found:
    """One function, as the last test run saw it."""

    file: str
    line: int
    name: str
    complexity: int
    coverage: float

    @property
    def key(self) -> str:
        return f"{self.file} {self.name}"

    @property
    def score(self) -> float:
        return self.complexity**2 * (1 - self.coverage) ** 3 + self.complexity


def functions(source: str) -> Iterator[tuple[str, int, int]]:
    """The name, line and complexity of each function, method and closure in `source`,
    named as coverage.py names them."""
    visitor = ComplexityVisitor.from_code(source)
    yield from _named(visitor.functions, "")
    for cls in visitor.classes:
        yield from _named(cls.methods, f"{cls.name}.")


def _named(found: Iterable[Function], prefix: str) -> Iterator[tuple[str, int, int]]:
    for function in found:
        name = prefix + function.name
        yield name, function.lineno, function.complexity
        yield from _named(function.closures, f"{name}.")


def measured() -> list[Found]:
    """Every Python function in the files of the last `pytest --cov`, from the folder it
    ran in."""
    run = coverage.Coverage()
    run.load()
    with tempfile.TemporaryDirectory() as folder:
        report = Path(folder) / "coverage.json"
        try:
            run.json_report(outfile=str(report))
        except NoDataError:
            raise NotMeasured("no coverage to read; run `uv run pytest --cov` first") from None
        files = json.loads(report.read_text())["files"]
    return [
        Found(file, line, name, complexity, _covered(data["functions"], name))
        for file, data in files.items()
        for name, line, complexity in functions(Path(file).read_text())
    ]


def _covered(files_functions: dict[str, Any], name: str) -> float:
    if name not in files_functions:
        return 0.0
    return files_functions[name]["summary"]["percent_covered"] / 100


def measured_javascript(folders: list[str], project: Path) -> list[Found]:
    """Every JavaScript function in `folders` that the project's ESLint config does not
    ignore, as the Node processes of the last `pytest --cov` ran it."""
    if not folders:
        return []
    if not (project / NODE_COVERAGE).is_dir():
        raise NotMeasured(
            "no coverage of the JavaScript to read; run `npm ci` and `uv run pytest --cov` first"
        )
    script = Path(__file__).with_name("crap.mjs")
    result = subprocess.run(
        ["node", str(script), NODE_COVERAGE, *folders], cwd=project, capture_output=True, text=True
    )
    if result.returncode:
        raise NotMeasured(f"could not score the JavaScript: {result.stderr.strip()}")
    return [Found(**function) for function in json.loads(result.stdout)]


def problems(scores: list[Found], limit: float, exceptions: dict[str, Any]) -> list[str]:
    """What is wrong, the highest score first: functions over their limit, then
    exceptions that nothing needs or that give no reason."""
    over = [f for f in scores if f.score > _limit(f, limit, exceptions)]
    needed = {f.key for f in scores if f.score > limit}
    return [
        *(_over(f, limit, exceptions) for f in sorted(over, key=lambda f: -f.score)),
        *(
            f"exception {key!r}: no function there is over {limit}; remove it"
            for key in sorted(set(exceptions) - needed)
        ),
        *(f"exception {key!r}: needs a reason" for key in _unexplained(exceptions)),
    ]


def _unexplained(exceptions: dict[str, Any]) -> list[str]:
    return sorted(key for key, e in exceptions.items() if not e.get("reason", "").strip())


def _limit(found: Found, limit: float, exceptions: dict[str, Any]) -> float:
    return exceptions[found.key]["max"] if found.key in exceptions else limit


def _over(found: Found, limit: float, exceptions: dict[str, Any]) -> str:
    allowed = _limit(found, limit, exceptions)
    remedy = "split it" if found.complexity > allowed else "test it"
    excused = f" (its exception allows {allowed})" if found.key in exceptions else ""
    return (
        f"{found.score:6.1f}  {found.file}:{found.line} {found.name}  complexity "
        f"{found.complexity}, coverage {found.coverage:.0%}: {remedy}{excused}"
    )


def main() -> int:
    rules = tomllib.loads(Path("pyproject.toml").read_text())["tool"]["crap"]
    limit, exceptions = rules["max"], rules.get("exceptions", {})
    try:
        scores = [*measured(), *measured_javascript(rules.get("javascript", []), Path.cwd())]
    except NotMeasured as error:
        print(error, file=sys.stderr)
        return 2
    wrong = problems(scores, limit, exceptions)
    if wrong:
        print(f"CRAP over {limit}, or an exception to fix (ADR 0038):", *wrong, sep="\n")
        return 1
    count = "1 function" if len(scores) == 1 else f"{len(scores)} functions"
    excused = f" without an exception ({len(exceptions)})" if exceptions else ""
    print(f"ok: {count}, none over {limit}{excused}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
