"""`archview check` at a workspace root (ADR 0012): one run, one exit code."""

from __future__ import annotations

import io
import json
import shutil
from pathlib import Path

import pytest

from archview.cli import main
from archview.render.workspace import workspace_to_text
from archview.rules.report import Report, WorkspaceReport
from tests.test_golden import check as golden

FIXTURES = Path(__file__).parent / "fixtures"
FIXTURE = FIXTURES / "workspace"


@pytest.fixture
def repo(tmp_path):
    """A writable copy of the (non-workspace) fixture project."""
    shutil.copytree(FIXTURES / "sample", tmp_path / "sample")
    return tmp_path


def run(capsys, *argv: str) -> tuple[int, str]:
    code = main(list(argv))
    return code, capsys.readouterr().out


def workspace_dir(tmp_path: Path, **workspace_table) -> Path:
    """A writable copy of FIXTURE with its root `[archview.workspace]` table replaced
    by `workspace_table` (packages default to core/plugin), so a test can vary one rule
    without touching the others."""
    shutil.copytree(FIXTURE, tmp_path, dirs_exist_ok=True)
    table = {"packages": ["core", "plugin"], **workspace_table}
    lines = ["[archview.workspace]", f"packages = {json.dumps(table['packages'])}"]
    if "allowed" in table:
        lines.append("[archview.workspace.allowed]")
        lines += [
            f"{name} = {json.dumps(list(targets))}" for name, targets in table["allowed"].items()
        ]
    (tmp_path / "archview.toml").write_text("\n".join(lines) + "\n")
    return tmp_path


def test_check_at_a_workspace_root_checks_every_package(capsys):
    assert main(["check", str(FIXTURE)]) == 0
    out = capsys.readouterr().out
    assert "core" in out
    assert "between packages" in out


def test_check_at_a_workspace_root_fails_on_a_cross_package_violation(tmp_path, capsys):
    root = workspace_dir(tmp_path, allowed={"core": (), "plugin": ()})

    assert main(["check", str(root)]) == 1
    assert "plugin -> core" in capsys.readouterr().out


def test_the_stop_hook_blocks_on_a_cross_package_violation(tmp_path, capsys, monkeypatch):
    root = workspace_dir(tmp_path, allowed={"core": (), "plugin": ()})
    monkeypatch.setattr("sys.stdin", io.StringIO("{}"))

    code = main(["check", "--stop-hook", str(root)])

    assert code == 2
    assert "plugin -> core" in capsys.readouterr().err


def test_the_json_envelope(tmp_path, capsys):
    root = workspace_dir(tmp_path, allowed={"core": (), "plugin": ()})

    assert main(["check", str(root), "--format", "json"]) == 1
    data = json.loads(capsys.readouterr().out)

    assert data["workspace"] == root.name
    assert data["ok"] is False
    assert [p["package"] for p in data["packages"]] == ["core"]
    assert data["between"]["problems"][0]["from"] == "plugin"


def test_a_repo_without_a_workspace_table_is_unchanged(repo, capsys):
    """The existing single-package output must not move: this compares byte for byte
    against the golden file pinned before workspace mode existed, not just the
    presence or absence of the new keys."""
    run(capsys, "init", str(repo))
    rules = repo / "archview.toml"
    rules.write_text(rules.read_text().replace("fail_on_cycles = false", "fail_on_cycles = true"))

    code, out = run(capsys, "check", str(repo), "--format", "json")

    assert code == 1
    data = json.loads(out)
    assert "workspace" not in data
    assert "packages" not in data
    golden("sample-check.json", out)


def test_a_workspace_root_does_not_ask_you_to_pick_a_package(tmp_path, capsys):
    root = workspace_dir(tmp_path)
    assert main(["check", str(root)]) == 0


def test_check_with_a_package_checks_that_package_alone(capsys):
    """`--package` drills `check` into one member exactly as it already does for
    `graph`/`cycles` - the same rules, the same exit code, as if run inside that
    package's own directory."""
    assert main(["check", str(FIXTURE), "--package", "core"]) == 0
    assert "ok: core" in capsys.readouterr().out


def test_check_with_a_package_that_has_no_rules_fails_clearly(capsys):
    assert main(["check", str(FIXTURE), "--package", "plugin"]) == 2
    assert "no archview.toml" in capsys.readouterr().err


def test_check_with_an_unknown_package_fails_clearly(capsys):
    assert main(["check", str(FIXTURE), "--package", "bogus"]) == 2
    assert "no package 'bogus' in workspace" in capsys.readouterr().err


def test_the_header_columns_and_the_summary_are_pinned_exactly():
    """The header column width is reflow-sensitive - it is derived from the longest
    package name, so it silently changes whenever a package is added or removed
    (N1: identical input must give byte-identical output). Pin the literal lines,
    padding included, rather than only checking a substring appears somewhere.

    This also pins the summary line's package count: it must report every workspace
    member (from `between.components`, which lists all of them), not just the ones
    checked inside - a bare `len(report.packages)` undercounts a workspace where a
    member has no rules file of its own, as `plugin` does not in the real fixture.
    """
    a = Report("a", ("a",), (), ())
    bcdef = Report("bcdef", ("bcdef",), (), ())
    between = Report("workspace", ("a", "bcdef", "uncheckable"), (), ())
    report = WorkspaceReport("workspace", (("a", a), ("bcdef", bcdef)), between)

    text = workspace_to_text(report)

    assert text.splitlines() == [
        "a      ok",
        "bcdef  ok",
        "between packages  ok",
        "ok: workspace, 3 packages (2 checked inside), no failing problems",
    ]


def test_the_summary_does_not_qualify_the_count_when_every_package_has_rules():
    a = Report("a", ("a",), (), ())
    between = Report("workspace", ("a",), (), ())
    report = WorkspaceReport("workspace", (("a", a),), between)

    text = workspace_to_text(report)

    assert text.splitlines()[-1] == "ok: workspace, 1 package, no failing problems"


def test_graph_at_a_workspace_root_shows_the_packages(capsys):
    assert main(["graph", str(FIXTURE)]) == 0
    out = capsys.readouterr().out
    assert "plugin" in out and "core" in out


def test_graph_with_a_package_drills_in(capsys):
    assert main(["graph", str(FIXTURE), "--package", "core"]) == 0
    assert "ports" in capsys.readouterr().out


def test_graph_with_an_unknown_package_fails_clearly(capsys):
    assert main(["graph", str(FIXTURE), "--package", "bogus"]) == 2
    assert "no package 'bogus' in workspace" in capsys.readouterr().err


def test_cycles_at_a_workspace_root_finds_none_in_the_fixture(capsys):
    assert main(["cycles", str(FIXTURE)]) == 0
    assert "no cycles under workspace" in capsys.readouterr().out


def test_cycles_at_a_workspace_root_follows_a_line_to_a_published_component(tmp_path, capsys):
    """plugin's import lands on `core.ports`, the component core publishes: the cycle is
    still core and plugin, with both steps and their imports."""
    root = workspace_dir(tmp_path, allowed={"core": ("plugin",), "plugin": ("core",)})
    rules = root / "core" / "archview.toml"
    roots = 'source_roots = ["src"]'
    rules.write_text(rules.read_text().replace(roots, roots + '\npublic = ["ports"]'))
    (root / "core" / "src" / "core" / "uses_plugin.py").write_text("from plugin import Adapter\n")

    code, out = run(capsys, "cycles", str(root))

    assert code == 0
    assert "core -> plugin -> core" in out
    assert "src/core/uses_plugin.py:1  from plugin import Adapter" in out
    assert "src/plugin/adapter.py:8  from core.ports import Port" in out


def test_cycles_with_a_package_drills_in(capsys):
    assert main(["cycles", str(FIXTURE), "--package", "core"]) == 0
    assert "no cycles under core" in capsys.readouterr().out


def test_metrics_with_a_package_drills_in(capsys):
    """`_metrics` used `_open(args)` directly, skipping `_workspace_member` - so
    `--package` at a workspace root failed with "no package … (found: none)" even
    though the workspace listed packages (a review fix)."""
    assert main(["metrics", str(FIXTURE), "--package", "core"]) == 0
    out = capsys.readouterr().out
    assert "model" in out
    assert "ports" in out


def test_metrics_with_an_unknown_package_fails_clearly(capsys):
    assert main(["metrics", str(FIXTURE), "--package", "bogus"]) == 2
    assert "no package 'bogus' in workspace" in capsys.readouterr().err


def test_deps_with_a_package_drills_in(capsys):
    """`deps`/`why`/`rdeps` all go through `_query_model`, which had the same bug as
    `_metrics` (Fix 3)."""
    assert main(["deps", "ports", str(FIXTURE), "--package", "core"]) == 0
    assert "model" in capsys.readouterr().out


def test_rdeps_with_a_package_drills_in(capsys):
    assert main(["rdeps", "model", str(FIXTURE), "--package", "core"]) == 0
    assert "ports" in capsys.readouterr().out


def test_why_with_a_package_drills_in(capsys):
    assert main(["why", "ports", "model", str(FIXTURE), "--package", "core"]) == 0
    assert "core.ports -> core.model" in capsys.readouterr().out


def test_deps_with_an_unknown_package_fails_clearly(capsys):
    assert main(["deps", "ports", str(FIXTURE), "--package", "bogus"]) == 2
    assert "no package 'bogus' in workspace" in capsys.readouterr().err


@pytest.mark.parametrize("command", ["graph", "cycles"])
@pytest.mark.parametrize("flag", ["--root", "--hide-tests", "--fold-root-modules"])
def test_a_package_scoped_flag_at_a_workspace_root_is_rejected(capsys, command, flag):
    """Silently ignoring `--root`/`--hide-tests`/`--externals` at a workspace root
    would let a user believe they had scoped the view down when they had not."""
    argv = [command, str(FIXTURE), flag]
    if flag == "--root":
        argv.append("core")

    assert main(argv) == 2
    err = capsys.readouterr().err
    assert flag in err
    assert "--package" in err


def test_externals_at_a_workspace_root_is_rejected_for_graph(capsys):
    assert main(["graph", str(FIXTURE), "--externals"]) == 2
    err = capsys.readouterr().err
    assert "--externals" in err
    assert "--package" in err


def test_runtime_only_at_a_workspace_root_is_rejected_for_cycles(capsys):
    """`--runtime-only` is the same class of bug as `--root`/`--hide-tests`/
    `--externals`: `cycles` accepts it (`_query_options`), but at a workspace root it
    was silently ignored - `workspace_cycles` never filters by it. `graph` has no
    `--runtime-only` flag at all, so it needs no rejection there."""
    assert main(["cycles", str(FIXTURE), "--runtime-only"]) == 2
    err = capsys.readouterr().err
    assert "--runtime-only" in err
    assert "--package" in err


@pytest.mark.parametrize("fmt", ["--mermaid", "--dot"])
def test_graph_at_a_workspace_root_marks_a_cross_package_violation(tmp_path, capsys, fmt):
    """Mirrors test_cli_check.py::test_graph_prints_mermaid_with_violations_marked:
    `_graph`'s workspace branch wires `violating_edges(view,
    failing_imports(check_workspace(ws).between))` into `dot`/`mermaid` output so a
    broken cross-package rule is highlighted without a flag - this pins that it
    actually highlights one, not just that the wiring exists."""
    root = workspace_dir(tmp_path, allowed={"core": (), "plugin": ()})

    code, out = run(capsys, "graph", str(root), fmt)

    assert code == 0
    if fmt == "--mermaid":
        assert "n_plugin -. 1 ✗ .-> n_core" in out
    else:
        assert '"plugin" -> "core" [label="1" color="#d9480f" style="dashed"' in out


def add_ab_scope(scope: Path, package: str) -> None:
    """A package `package` at `scope` whose rules say its children `a` and `b` may not
    import each other, and one violation: `a.x` imports `b.y`."""
    (scope / "a").mkdir(parents=True)
    (scope / "b").mkdir()
    (scope / "__init__.py").write_text("")
    (scope / "a/__init__.py").write_text("")
    (scope / "a/x.py").write_text(f"from {package}.b import y\n")
    (scope / "b/__init__.py").write_text("")
    (scope / "b/y.py").write_text("")
    (scope / "archview.toml").write_text("[archview.allowed]\na = []\nb = []\n")


def add_engine_scope(root: Path) -> None:
    """Give workspace member `core` a nested scope, `core.engine`, whose rules `a` and
    `b` may not import each other, and one violation: `a.x` imports `b.y`."""
    add_ab_scope(root / "core/src/core/engine", "core.engine")
    rules = root / "core/archview.toml"
    rules.write_text(rules.read_text() + "engine = []\n")


def test_a_nested_rules_file_in_a_member_without_rules_is_named(tmp_path, capsys):
    """`plugin` has no rules file, so nothing checks inside it; its nested file must
    say so rather than pass unread."""
    root = workspace_dir(tmp_path)
    add_ab_scope(root / "plugin/src/plugin/eng", "plugin.eng")
    message = (
        "plugin/src/plugin/eng/archview.toml is not checked: plugin has no rules file of its own"
    )

    code, out = run(capsys, "check", str(root))

    assert code == 0
    assert f"  warning: {message}\n" in out

    code, out = run(capsys, "check", str(root), "--format", "json")

    assert code == 0
    warnings = json.loads(out)["between"]["warnings"]
    assert {"kind": "unchecked_rules_file", "message": message} in warnings


def test_a_nested_scope_inside_a_member_fails_the_workspace(tmp_path, capsys):
    root = workspace_dir(tmp_path)
    add_engine_scope(root)

    code, out = run(capsys, "check", str(root), "--format", "json")

    assert code == 1
    data = json.loads(out)
    assert data["ok"] is False
    core = data["packages"][0]
    [scope] = core["scopes"]
    assert scope["project"] == "core.engine"
    assert sum(p["fails"] for p in scope["problems"]) == 1

    code, out = run(capsys, "check", str(root))
    assert code == 1
    assert "  core.engine (src/core/engine/archview.toml)  1 problem" in out


def test_update_baseline_writes_a_baseline_per_member_scope(tmp_path, capsys):
    root = workspace_dir(tmp_path)
    add_engine_scope(root)

    code, out = run(capsys, "check", str(root), "--update-baseline")

    assert code == 0
    assert "core/src/core/engine/archview-baseline.json (1 known problems)" in out
    assert (root / "core/src/core/engine/archview-baseline.json").is_file()


def test_update_baseline_writes_nothing_when_a_later_member_is_broken(tmp_path, capsys):
    """Every baseline is worked out before any is written, so a broken nested file in
    `plugin` cannot leave `core`'s baseline written without its `wrote` line."""
    root = workspace_dir(tmp_path)
    (root / "plugin/archview.toml").write_text(
        '[archview]\npackage = "plugin"\nsource_roots = ["src"]\n'
    )
    add_ab_scope(root / "plugin/src/plugin/eng", "plugin.eng")
    (root / "plugin/src/plugin/eng/archview.toml").write_text("[archview.allowed\n")

    code, out = run(capsys, "check", str(root), "--update-baseline")

    assert code == 2
    assert out == ""
    assert not (root / "core/archview-baseline.json").exists()


def test_update_baseline_writes_member_and_workspace_baselines_then_the_check_passes(
    tmp_path, capsys
):
    """A member's configured baseline need not exist yet: the workspace baseline is
    worked out from the rules between packages alone."""
    root = workspace_dir(tmp_path)
    (root / "archview.toml").write_text(
        '[archview.workspace]\npackages = ["core", "plugin"]\nbaseline = "ws-baseline.json"\n'
        "[archview.workspace.allowed]\ncore = []\nplugin = []\n"
    )
    rules = root / "core/archview.toml"
    rules.write_text(
        rules.read_text().replace("[archview]\n", '[archview]\nbaseline = "known.json"\n')
    )

    code, out = run(capsys, "check", str(root), "--update-baseline")

    assert code == 0
    assert (root / "core/known.json").is_file()
    assert out.splitlines()[-1].endswith("ws-baseline.json (1 known problems)")
    assert run(capsys, "check", str(root))[0] == 0
