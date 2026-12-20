"""scripts/crap.py holds every function to a CRAP score (ADR 0038)."""

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).parent.parent
SCRIPT = REPO / "scripts" / "crap.py"

spec = importlib.util.spec_from_file_location("crap", SCRIPT)
assert spec is not None and spec.loader is not None
crap = importlib.util.module_from_spec(spec)
sys.modules["crap"] = crap  # dataclasses looks its module up there
spec.loader.exec_module(crap)

EXCUSED = {"a.py f": {"max": 9, "reason": "three flat checks"}}


def found(complexity: int, coverage: float = 1.0, name: str = "f"):
    return crap.Found("a.py", 1, name, complexity, coverage)


@pytest.mark.parametrize(
    ("complexity", "coverage", "score"),
    [(5, 1.0, 5), (5, 0.0, 30), (10, 0.5, 22.5)],
)
def test_the_score_grows_with_complexity_and_with_what_no_test_runs(complexity, coverage, score):
    assert found(complexity, coverage).score == score


def test_functions_methods_and_closures_have_the_names_coverage_gives_them():
    source = """
def outer(x):
    def inner(y):
        return y if y else 0
    return inner(x)

class Box:
    def open(self):
        for _ in self.items:
            pass
"""

    assert {(name, complexity) for name, _, complexity in crap.functions(source)} == {
        ("outer", 1),
        ("outer.inner", 2),
        ("Box.open", 2),
    }


def test_a_score_at_the_limit_passes():
    assert crap.problems([found(8)], 8, {}) == []


def test_a_complex_function_is_told_to_split():
    (problem,) = crap.problems([found(12)], 8, {})

    assert "a.py:1 f" in problem
    assert "12.0" in problem
    assert "split it" in problem


def test_a_simple_function_without_tests_is_told_to_get_some():
    (problem,) = crap.problems([found(5, 0.0)], 8, {})

    assert "30.0" in problem
    assert "test it" in problem


def test_the_worst_comes_first():
    first, second = crap.problems([found(9, name="g"), found(20, name="h")], 8, {})

    assert "h" in first.split()
    assert "g" in second.split()


def test_an_exception_passes_up_to_its_own_limit():
    assert crap.problems([found(9)], 8, EXCUSED) == []

    (problem,) = crap.problems([found(10)], 8, EXCUSED)
    assert "its exception allows 9" in problem


@pytest.mark.parametrize("scores", [[found(8)], []], ids=["improved", "gone"])
def test_an_exception_nothing_needs_has_to_go(scores):
    (problem,) = crap.problems(scores, 8, EXCUSED)

    assert "a.py f" in problem
    assert "remove" in problem


def test_an_exception_without_a_reason_is_refused():
    (problem,) = crap.problems([found(9)], 8, {"a.py f": {"max": 9, "reason": " "}})

    assert "reason" in problem


PROJECT = """
[tool.coverage.run]
source = ["pkg"]
branch = true

[tool.crap]
max = {limit}
"""

BRANCHY = "def pick(n):\n" + "".join(f"    if n == {n}:\n        return {n}\n" for n in range(4))


def run(folder: Path, limit: int) -> subprocess.CompletedProcess[str]:
    """The script on a small project whose tests call `pick` once."""
    (folder / "pkg").mkdir()
    (folder / "pkg" / "__init__.py").write_text(BRANCHY)
    (folder / "pyproject.toml").write_text(PROJECT.format(limit=limit))
    env = {k: v for k, v in os.environ.items() if not k.startswith(("COV_", "COVERAGE_"))}
    (folder / "once.py").write_text("import pkg\npkg.pick(0)\n")
    measure = [sys.executable, "-m", "coverage", "run", "once.py"]
    subprocess.run(measure, cwd=folder, env=env, check=True)
    return subprocess.run(
        [sys.executable, SCRIPT], cwd=folder, env=env, capture_output=True, text=True, check=False
    )


def test_the_script_fails_a_project_with_a_function_over_the_limit(tmp_path):
    result = run(tmp_path, limit=5)

    assert result.returncode == 1
    assert "pkg/__init__.py:1 pick" in result.stdout


def test_the_script_passes_a_project_within_the_limit(tmp_path):
    result = run(tmp_path, limit=30)

    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout == "ok: 1 function, none over 30\n"


def test_the_script_says_so_when_no_tests_were_measured(tmp_path):
    (tmp_path / "pyproject.toml").write_text(PROJECT.format(limit=8))

    result = subprocess.run(
        [sys.executable, SCRIPT], cwd=tmp_path, capture_output=True, text=True, check=False
    )

    assert result.returncode == 2
    assert "pytest --cov" in result.stderr
