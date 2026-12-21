"""scripts/crap.py holds every function to a CRAP score (ADRs 0038 and 0041)."""

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests.typescript_support import requires_node_packages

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


# ---------- JavaScript (ADR 0041) ----------

PAGE = """
export function pick(n) {
  if (n === 0) return "none";
  if (n === 1) return "one";
  return n === 2 ? "two" : "many";
}

export const ACTIONS = {
  close: (box) => { box.open = false; },
};

export function wire(box, { quiet = false } = {}) {
  box.onclick = () => box.others?.forEach((other) => (quiet ? other : box));
}
"""


@pytest.fixture
def page(tmp_path):
    """A small project whose only run calls `pick` once and `wire` without a click."""
    (tmp_path / "ui" / "vendor").mkdir(parents=True)
    (tmp_path / "ui" / "page.js").write_text(PAGE)
    (tmp_path / "ui" / "vendor" / "big.js").write_text("export const f = (a) => a || 1;\n")
    (tmp_path / "package.json").write_text('{"type": "module"}')
    (tmp_path / "eslint.config.js").write_text(
        'export default [{ ignores: ["ui/vendor/"] }, { files: ["**/*.js"] }];\n'
    )
    (tmp_path / "once.js").write_text(
        'import { pick, wire } from "./ui/page.js";\npick(0);\nwire({});\n'
    )
    return tmp_path


def use(project: Path) -> None:
    env = {**os.environ, "NODE_V8_COVERAGE": str(project / ".coverage-js")}
    subprocess.run(["node", "once.js"], cwd=project, env=env, check=True)


@requires_node_packages
def test_each_javascript_function_counts_on_its_own_without_third_party_code(page):
    use(page)

    scored = {f.name: f for f in crap.measured_javascript(["ui"], page)}

    assert {name: f.complexity for name, f in scored.items()} == {
        "pick": 4,
        "ACTIONS.close": 1,
        "wire": 3,  # two defaults; the click counts for itself
        "wire.box.onclick": 2,
        "wire.box.onclick.(anonymous)": 2,
    }
    assert scored["pick"].file == "ui/page.js"
    assert scored["pick"].line == 2


@requires_node_packages
def test_javascript_coverage_is_what_ran_of_the_functions_own_code(page):
    use(page)

    scored = {f.name: f.coverage for f in crap.measured_javascript(["ui"], page)}

    assert 0.2 < scored["pick"] < 0.6  # it stopped at the first return
    assert scored["ACTIONS.close"] == 0  # on one line with code that did run
    assert scored["wire"] == 1
    assert scored["wire.box.onclick"] == 0


@requires_node_packages
def test_javascript_coverage_adds_up_over_several_runs(page):
    use(page)
    (page / "once.js").write_text('import { pick } from "./ui/page.js";\n[1, 2, 3].map(pick);\n')
    use(page)

    scored = {f.name: f.coverage for f in crap.measured_javascript(["ui"], page)}

    assert scored["pick"] == 1


@requires_node_packages
def test_the_script_holds_javascript_to_the_same_limit_and_exceptions(page):
    use(page)
    (page / "pkg").mkdir()
    (page / "pkg" / "__init__.py").write_text("def f():\n    pass\n")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("COV_", "COVERAGE_"))}
    (page / "pyproject.toml").write_text(PROJECT.format(limit=5) + 'javascript = ["ui"]\n')
    (page / "once.py").write_text("import pkg\npkg.f()\n")
    subprocess.run([sys.executable, "-m", "coverage", "run", "once.py"], cwd=page, env=env)

    def script() -> subprocess.CompletedProcess[str]:
        command = [sys.executable, SCRIPT]
        return subprocess.run(command, cwd=page, env=env, capture_output=True, text=True)

    result = script()
    assert result.returncode == 1
    assert "ui/page.js:2 pick" in result.stdout
    assert "test it" in result.stdout

    with (page / "pyproject.toml").open("a") as rules:
        for name in ("pick", "wire.box.onclick", "wire.box.onclick.(anonymous)"):
            key = json.dumps(f"ui/page.js {name}")
            rules.write(f'[tool.crap.exceptions.{key}]\nmax = 20\nreason = "a demo"\n')
    assert script().stdout == "ok: 6 functions, none over 5 without an exception (3)\n"


@requires_node_packages
def test_the_script_says_so_when_no_javascript_test_was_measured(page):
    with pytest.raises(crap.NotMeasured, match="pytest --cov"):
        crap.measured_javascript(["ui"], page)


def test_a_project_without_javascript_needs_no_node(tmp_path):
    assert crap.measured_javascript([], tmp_path) == []
