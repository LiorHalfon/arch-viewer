"""Workspace mode: several packages checked and drawn as one architecture (issue #2)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from archview.model.graph import Model
from archview.project import Project
from archview.render.dot import to_dot
from archview.render.mermaid import to_mermaid
from archview.rules.baseline import baseline_of
from archview.rules.config import Config, ConfigError, WorkspaceRules
from archview.workspace import (
    Package,
    _owner,
    aliases,
    check_workspace,
    cross_edges,
    open_workspace,
    workspace_cycles,
    workspace_view,
)
from tests.typescript_support import requires_typescript

FIXTURE = Path(__file__).parent / "fixtures" / "workspace"
TS_FIXTURE = Path(__file__).parent / "fixtures" / "ts-workspace"


def _toml_scalar(value: object) -> str:
    if isinstance(value, str):
        return json.dumps(value)
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, tuple | list):
        return "[" + ", ".join(_toml_scalar(v) for v in value) + "]"
    raise TypeError(f"unsupported TOML value: {value!r}")


def _workspace_toml(table: dict) -> str:
    """A `[archview.workspace]` table, hand-rolled, from the same table shape parse_config reads."""
    lines = ["[archview.workspace]"]
    for key in ("packages", "fail_on_violations", "fail_on_cycles", "baseline"):
        if key in table:
            lines.append(f"{key} = {_toml_scalar(table[key])}")
    if "allowed" in table:
        lines.append("[archview.workspace.allowed]")
        lines += [f"{name} = {_toml_scalar(targets)}" for name, targets in table["allowed"].items()]
    for forbidden in table.get("forbidden", ()):
        lines.append("[[archview.workspace.forbidden]]")
        lines.append(f"from = {_toml_scalar(forbidden['from'])}")
        lines.append(f"to = {_toml_scalar(forbidden['to'])}")
    for exception in table.get("exceptions", ()):
        lines.append("[[archview.workspace.exceptions]]")
        keys = ("importer", "imported", "reason") + (("kind",) if "kind" in exception else ())
        lines += [f"{k} = {_toml_scalar(exception[k])}" for k in keys]
    return "\n".join(lines) + "\n"


def _prepare_workspace(tmp_path: Path, **workspace_table) -> Path:
    """A copy of FIXTURE at tmp_path with its root [archview.workspace] table replaced,
    so each test varies exactly one thing. Not yet opened, so a test can still edit a
    package's own files (a source file, its own archview.toml) before extraction runs."""
    shutil.copytree(FIXTURE, tmp_path, dirs_exist_ok=True)
    table = {"packages": ["core", "plugin"], **workspace_table}
    (tmp_path / "archview.toml").write_text(_workspace_toml(table))
    return tmp_path


def workspace_with(tmp_path: Path, **workspace_table):
    """`_prepare_workspace`, opened."""
    return open_workspace(_prepare_workspace(tmp_path, **workspace_table))


def not_allowed(report):
    return [p.components for p in report.problems if p.kind == "not_allowed"]


def _fake_project(repo: Path, package: str, language: str = "python") -> Project:
    """A `Project` with no real extraction behind it, for unit-testing `aliases`."""
    model = Model(project=package, nodes=(), imports=(), language=language)
    return Project(
        repo=repo, package=package, source_root=repo, config=Config(), config_path=None, model=model
    )


def _fake_package(name: str, path: Path) -> Package:
    project = _fake_project(path, name)
    return Package(
        name=name, path=path, aliases=frozenset({name}), project=project, has_rules=False
    )


def test_open_workspace_finds_every_listed_package():
    ws = open_workspace(FIXTURE)
    assert [p.name for p in ws.packages] == ["core", "plugin"]
    assert ws.name == "workspace"


def test_a_package_knows_whether_it_has_its_own_rules():
    ws = open_workspace(FIXTURE)
    by_name = {p.name: p for p in ws.packages}
    assert by_name["core"].has_rules is True
    assert by_name["plugin"].has_rules is False


def test_a_python_package_is_aliased_by_its_top_level_module():
    ws = open_workspace(FIXTURE)
    by_name = {p.name: p for p in ws.packages}
    assert "core" in by_name["core"].aliases


def test_owner_attributes_an_outside_name_to_a_sibling():
    ws = open_workspace(FIXTURE)
    by_name = {p.name: p for p in ws.packages}
    assert _owner("core", by_name["plugin"], ws.packages) == "core"
    assert _owner("openai", by_name["plugin"], ws.packages) is None


def test_aliases_includes_npm_name_with_and_without_scope(tmp_path):
    pkg_dir = tmp_path / "core-ts"
    pkg_dir.mkdir()
    (pkg_dir / "package.json").write_text(json.dumps({"name": "@acme/core"}))
    project = _fake_project(pkg_dir, "core-ts", language="typescript")

    assert aliases(project) == frozenset({"core-ts", "@acme/core", "core"})


def test_aliases_ignores_missing_or_malformed_package_json(tmp_path):
    pkg_dir = tmp_path / "widget"
    pkg_dir.mkdir()
    project = _fake_project(pkg_dir, "widget", language="typescript")
    assert aliases(project) == frozenset({"widget"})

    (pkg_dir / "package.json").write_text("{not valid json")
    assert aliases(project) == frozenset({"widget"})


def test_aliases_of_a_python_package_ignores_a_stray_package_json(tmp_path):
    # package.json is only consulted for TypeScript packages.
    (tmp_path / "package.json").write_text(json.dumps({"name": "unrelated"}))
    project = _fake_project(tmp_path, "core")
    assert aliases(project) == frozenset({"core"})


def test_owner_resolves_a_relative_typescript_import_to_a_sibling(tmp_path):
    (tmp_path / "component").mkdir()
    (tmp_path / "plugin").mkdir()
    component = _fake_package("component", (tmp_path / "component").resolve())
    plugin = _fake_package("plugin", (tmp_path / "plugin").resolve())

    outside = "../component/src/story"
    assert _owner(outside, plugin, (component, plugin)) == "component"


def test_owner_returns_none_for_a_relative_import_outside_any_package(tmp_path):
    (tmp_path / "plugin").mkdir()
    plugin = _fake_package("plugin", (tmp_path / "plugin").resolve())

    assert _owner("../elsewhere/src/story", plugin, (plugin,)) is None


# ---------- a TypeScript package in a workspace: the real extractor, not a fake Project ----------


@requires_typescript
def test_a_typescript_package_joins_the_workspace():
    ws = open_workspace(TS_FIXTURE)
    assert [p.name for p in ws.packages] == ["core", "web"]


@requires_typescript
def test_a_typescript_package_is_aliased_by_its_npm_name():
    ws = open_workspace(TS_FIXTURE)
    by_name = {p.name: p for p in ws.packages}
    assert by_name["core"].aliases == frozenset({"core", "@fixture/core"})


@requires_typescript
def test_every_typescript_alias_kind_is_attributed_to_the_sibling():
    """`web` reaches `core` three ways: a relative import the TypeScript extractor
    resolves and classifies as external (`../core`), its scoped npm name
    (`@fixture/core`), and its bare package name (`core`). All three must join to the
    same sibling."""
    ws = open_workspace(TS_FIXTURE)
    edges = cross_edges(ws).by_package
    assert list(edges) == [("web", "core")]
    assert len(edges[("web", "core")]) == 3


@requires_typescript
def test_the_typescript_workspace_passes_its_own_rules():
    report = check_workspace(open_workspace(TS_FIXTURE))
    assert not report.failed


def test_open_workspace_requires_a_workspace_table(tmp_path):
    (tmp_path / "archview.toml").write_text('[archview]\npackage = "root"\n')
    with pytest.raises(ConfigError, match=r"no \[archview\.workspace\] table"):
        open_workspace(tmp_path)


def test_open_workspace_error_uses_the_pyproject_table_name(tmp_path):
    """Every other rule name derives from `Config.table`; this one was hardcoded to
    "archview.workspace" (a review fix)."""
    (tmp_path / "pyproject.toml").write_text('[tool.archview]\npackage = "root"\n')
    with pytest.raises(ConfigError, match=r"no \[tool\.archview\.workspace\] table"):
        open_workspace(tmp_path)


def test_between_rules_use_the_pyproject_table_name(tmp_path):
    """`_between_config` hardcoded `table="archview.workspace"`; a workspace root whose
    rules live under `[tool.archview.workspace]` (a `pyproject.toml`) reported problems
    against an identifier that does not exist in that file (a review fix)."""
    shutil.copytree(FIXTURE, tmp_path, dirs_exist_ok=True)
    (tmp_path / "archview.toml").unlink()
    (tmp_path / "pyproject.toml").write_text(
        "[tool.archview.workspace]\n"
        'packages = ["core", "plugin"]\n\n'
        "[tool.archview.workspace.allowed]\n"
        "core = []\n"
        "plugin = []\n"
    )

    report = check_workspace(open_workspace(tmp_path))

    assert not_allowed(report.between) == [("plugin", "core")]
    assert report.between.problems[0].rule == "tool.archview.workspace.allowed.plugin"


def test_open_workspace_rejects_two_packages_with_the_same_name(tmp_path):
    (tmp_path / "a" / "shared").mkdir(parents=True)
    (tmp_path / "a" / "shared" / "__init__.py").write_text("")
    (tmp_path / "b" / "shared").mkdir(parents=True)
    (tmp_path / "b" / "shared" / "__init__.py").write_text("")
    (tmp_path / "archview.toml").write_text('[archview.workspace]\npackages = ["a", "b"]\n')

    with pytest.raises(ConfigError, match="both named 'shared'") as excinfo:
        open_workspace(tmp_path)
    message = str(excinfo.value)
    assert str((tmp_path / "a").resolve()) in message
    assert str((tmp_path / "b").resolve()) in message


def test_the_fixture_workspace_passes():
    report = check_workspace(open_workspace(FIXTURE))
    assert not report.failed


def test_a_package_without_rules_is_not_checked_inside():
    report = check_workspace(open_workspace(FIXTURE))
    assert [name for name, _ in report.packages] == ["core"]


def test_a_cross_package_import_that_is_not_allowed_fails(tmp_path):
    ws = workspace_with(tmp_path, allowed={"core": (), "plugin": ()})
    report = check_workspace(ws)
    assert not_allowed(report.between) == [("plugin", "core")]
    assert report.failed


def test_a_package_missing_from_the_workspace_allow_list_is_undeclared(tmp_path):
    ws = workspace_with(tmp_path, allowed={"core": ()})
    report = check_workspace(ws)
    assert [p.kind for p in report.between.problems if p.components == ("plugin",)] == [
        "undeclared"
    ]


def test_a_workspace_exception_exempts_a_cross_package_import(tmp_path):
    ws = workspace_with(
        tmp_path,
        allowed={"core": (), "plugin": ()},
        exceptions=[{"importer": "plugin.adapter", "imported": "core", "reason": "the port"}],
    )
    assert not check_workspace(ws).failed


def test_a_packages_own_exception_does_not_exempt_a_cross_package_import(tmp_path):
    """Only [[archview.workspace.exceptions]] may exempt a cross-package edge; a
    package's own [[archview.exceptions]] must not silently cancel a workspace rule
    (ADR 0011 widened exceptions to cover outside edges, and a package's own rules file is
    not the authority for what crosses a package line)."""
    root = _prepare_workspace(tmp_path, allowed={"core": (), "plugin": ()})
    (root / "plugin" / "archview.toml").write_text(
        '[archview]\npackage = "plugin"\nsource_roots = ["src"]\n\n'
        "[[archview.exceptions]]\n"
        'importer = "plugin.adapter"\n'
        'imported = "core"\n'
        'reason = "must not exempt a workspace rule"\n'
    )

    report = check_workspace(open_workspace(root))

    assert not_allowed(report.between) == [("plugin", "core")]
    assert report.failed


def test_a_third_party_import_is_not_a_cross_package_edge(tmp_path):
    """plugin imports openai, which is nobody's sibling."""
    ws = workspace_with(tmp_path, allowed={"core": (), "plugin": ("core",)})
    assert "openai" not in {t for _, t in cross_edges(ws).by_package}


def test_a_workspace_baseline_makes_a_known_problem_not_fail(tmp_path):
    raw_ws = workspace_with(tmp_path / "raw", allowed={"core": (), "plugin": ()})
    raw = check_workspace(raw_ws)
    assert raw.failed

    ws_root = tmp_path / "ws"
    ws = workspace_with(
        ws_root, allowed={"core": (), "plugin": ()}, baseline="archview-baseline.json"
    )
    (ws_root / "archview-baseline.json").write_text(baseline_of(raw.between).to_json())

    report = check_workspace(ws)
    assert not report.between.failed
    assert any(p.baselined for p in report.between.problems)


def test_a_missing_workspace_baseline_raises_a_config_error(tmp_path):
    ws = workspace_with(
        tmp_path, allowed={"core": (), "plugin": ()}, baseline="archview-baseline.json"
    )
    with pytest.raises(ConfigError, match=r"archview-baseline\.json"):
        check_workspace(ws)


TYPE_CHECKING_ADAPTER = '''"""A cross-package import that exists only for type checking."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from core.ports import Port


class Adapter:
    def __init__(self, port: "Port") -> None:
        self.port = port
'''


def test_a_type_checking_only_cross_package_import_is_included_by_default(tmp_path):
    """type_checking_imports now defaults to "include" (issue #8): a type-only
    cross-package import is a dependency across the workspace boundary too, so it is
    counted unless a package's own rules file opts out."""
    root = _prepare_workspace(tmp_path, allowed={"core": (), "plugin": ()})
    (root / "plugin" / "src" / "plugin" / "adapter.py").write_text(TYPE_CHECKING_ADAPTER)

    report = check_workspace(open_workspace(root))

    assert "core" in {t for _, t in cross_edges(open_workspace(root)).by_package}
    assert report.between.failed


def test_a_type_checking_only_cross_package_import_counts_when_included(tmp_path):
    root = _prepare_workspace(tmp_path, allowed={"core": (), "plugin": ()})
    (root / "plugin" / "src" / "plugin" / "adapter.py").write_text(TYPE_CHECKING_ADAPTER)
    (root / "plugin" / "archview.toml").write_text(
        '[archview]\npackage = "plugin"\nsource_roots = ["src"]\n'
        'type_checking_imports = "include"\n'
    )

    report = check_workspace(open_workspace(root))

    assert not_allowed(report.between) == [("plugin", "core")]
    assert report.failed


def test_a_type_only_workspace_exception_exempts_a_type_only_cross_package_import(tmp_path):
    """`exemption` is shared by the package-level and workspace-level paths, so a
    `kind = "type_only"` exception works here too (issue #8)."""
    root = _prepare_workspace(
        tmp_path,
        allowed={"core": (), "plugin": ()},
        exceptions=[
            {
                "importer": "plugin.adapter",
                "imported": "core",
                "reason": "prop shapes only",
                "kind": "type_only",
            }
        ],
    )
    (root / "plugin" / "src" / "plugin" / "adapter.py").write_text(TYPE_CHECKING_ADAPTER)

    report = check_workspace(open_workspace(root))

    assert not report.between.failed


def test_a_type_only_workspace_exception_does_not_exempt_a_value_import(tmp_path):
    """The whole point, at workspace level too: the carve-out must not widen to the
    call it forbids - the fixture's plugin.adapter imports core.ports.Port for real."""
    ws = workspace_with(
        tmp_path,
        allowed={"core": (), "plugin": ()},
        exceptions=[
            {
                "importer": "plugin.adapter",
                "imported": "core",
                "reason": "prop shapes only",
                "kind": "type_only",
            }
        ],
    )

    report = check_workspace(ws)

    assert not_allowed(report.between) == [("plugin", "core")]
    assert report.failed


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("type_checking_imports", '"include"'),
        ("externals_undeclared", '"error"'),
    ],
)
def test_an_inert_key_at_a_workspace_root_is_an_error(tmp_path, key, value):
    """Both are read into the root `Config` and never consulted there - each package
    is checked with its own config, and `between` with a `Config` `_between_config`
    builds fresh, which does not carry `externals_undeclared` either - so writing
    either at a workspace root used to read as applied when it was not (issue #8;
    `externals_undeclared`, review)."""
    root = _prepare_workspace(tmp_path, allowed={"core": (), "plugin": ("core",)})
    text = (root / "archview.toml").read_text()
    (root / "archview.toml").write_text(f"[archview]\n{key} = {value}\n" + text)
    with pytest.raises(ConfigError, match=key):
        open_workspace(root)


def test_a_cycle_between_packages_fails_by_default(tmp_path):
    root = _prepare_workspace(tmp_path, allowed={"core": ("plugin",), "plugin": ("core",)})
    (root / "core" / "src" / "core" / "uses_plugin.py").write_text("from plugin import Adapter\n")

    report = check_workspace(open_workspace(root))

    cycles = [p for p in report.between.problems if p.kind == "cycle"]
    assert [c.components for c in cycles] == [("core", "plugin")]
    assert cycles[0].fails
    assert report.between.failed


def test_fail_on_cycles_false_suppresses_the_cross_package_cycle(tmp_path):
    root = _prepare_workspace(
        tmp_path,
        allowed={"core": ("plugin",), "plugin": ("core",)},
        fail_on_cycles=False,
    )
    (root / "core" / "src" / "core" / "uses_plugin.py").write_text("from plugin import Adapter\n")

    report = check_workspace(open_workspace(root))

    cycles = [p for p in report.between.problems if p.kind == "cycle"]
    assert cycles and not cycles[0].fails
    assert not report.between.failed


def test_the_workspace_view_is_the_packages_and_their_edges():
    view = workspace_view(open_workspace(FIXTURE))
    assert [n.id for n in view.nodes] == ["core", "plugin"]
    assert [(e.source, e.target, e.count) for e in view.edges] == [("plugin", "core", 1)]


def test_the_workspace_view_layers_the_packages():
    view = workspace_view(open_workspace(FIXTURE))
    layers = {n.id: n.layer for n in view.nodes}
    assert layers["plugin"] < layers["core"] or layers["core"] < layers["plugin"]


def test_a_package_node_counts_its_modules():
    view = workspace_view(open_workspace(FIXTURE))
    assert {n.id: n.module_count for n in view.nodes}["core"] == 3


def test_workspace_cycles_finds_none_in_the_fixture():
    assert workspace_cycles(open_workspace(FIXTURE)) == ()


@pytest.mark.parametrize("public", [None, '["ports"]'])
def test_workspace_cycles_reports_a_cross_package_cycle_with_a_path(tmp_path, public):
    """The same path whether or not core publishes `ports`: the line from plugin then lands
    on `core.ports` in the view, yet the cycle is between the packages (ADR 0013)."""
    root = _prepare_workspace(tmp_path, allowed={"core": ("plugin",), "plugin": ("core",)})
    core_rules(root, public)
    (root / "core" / "src" / "core" / "uses_plugin.py").write_text("from plugin import Adapter\n")

    found = workspace_cycles(open_workspace(root))

    assert [c.members for c in found] == [("core", "plugin")]
    assert found[0].path == ("core", "plugin", "core")
    assert [s.imports[0].text for s in found[0].steps] == [
        "from plugin import Adapter",
        "from core.ports import Port",
    ]


def core_rules(root: Path, public: str | None) -> None:
    """Rewrite core's own rules file, optionally declaring a public surface."""
    line = f"public = {public}\n" if public is not None else ""
    (root / "core" / "archview.toml").write_text(
        '[archview]\npackage = "core"\nsource_roots = ["src"]\n'
        + line
        + '[archview.allowed]\nmodel = []\nports = ["model"]\n'
    )


def plugin_imports(root: Path, statement: str) -> None:
    (root / "plugin" / "src" / "plugin" / "adapter.py").write_text(statement + "\n")


def test_a_cross_package_import_is_attributed_to_its_component(tmp_path):
    root = _prepare_workspace(tmp_path, allowed={"core": (), "plugin": ("core",)})
    plugin_imports(root, "from core.ports import Port\nfrom core.model import Thing")
    edges = cross_edges(open_workspace(root))
    assert set(edges.by_package) == {("plugin", "core")}
    assert set(edges.by_component) == {("plugin", "core.ports"), ("plugin", "core.model")}
    assert edges.unplaced == ()


def test_an_aliased_re_export_is_attributed_to_the_real_module(tmp_path):
    """The case that rules out reading the import line as text."""
    root = _prepare_workspace(tmp_path, allowed={"core": (), "plugin": ("core",)})
    plugin_imports(root, "from core import model as m2")
    edges = cross_edges(open_workspace(root))
    assert set(edges.by_component) == {("plugin", "core.model")}


def test_by_package_is_unchanged_by_component_attribution(tmp_path):
    """The package-level view of the same edges must not move."""
    root = _prepare_workspace(tmp_path, allowed={"core": (), "plugin": ("core",)})
    plugin_imports(root, "from core.ports import Port")
    edges = cross_edges(open_workspace(root))
    assert [(s, t, len(i)) for (s, t), i in edges.by_package.items()] == [("plugin", "core", 1)]


def test_reaching_a_private_component_fails(tmp_path):
    root = _prepare_workspace(tmp_path, allowed={"core": (), "plugin": ("core",)})
    core_rules(root, '["ports"]')
    plugin_imports(root, "from core.model import Thing")
    report = check_workspace(open_workspace(root))
    assert [(p.kind, p.components) for p in report.between.problems] == [
        ("private", ("plugin", "core.model"))
    ]
    assert report.failed


def test_reaching_a_public_component_passes(tmp_path):
    root = _prepare_workspace(tmp_path, allowed={"core": (), "plugin": ("core",)})
    core_rules(root, '["ports"]')
    plugin_imports(root, "from core.ports import Port")
    assert not check_workspace(open_workspace(root)).failed


def test_a_package_with_no_public_list_publishes_everything(tmp_path):
    """Every workspace that existed before this feature keeps its meaning."""
    root = _prepare_workspace(tmp_path, allowed={"core": (), "plugin": ("core",)})
    core_rules(root, None)
    plugin_imports(root, "from core.model import Thing")
    assert not check_workspace(open_workspace(root)).failed


def test_an_empty_public_list_publishes_nothing(tmp_path):
    root = _prepare_workspace(tmp_path, allowed={"core": (), "plugin": ("core",)})
    core_rules(root, "[]")
    plugin_imports(root, "from core.ports import Port")
    assert [p.kind for p in check_workspace(open_workspace(root)).between.problems] == ["private"]


def test_a_qualified_grant_narrows(tmp_path):
    root = _prepare_workspace(tmp_path, allowed={"core": (), "plugin": ("core.ports",)})
    core_rules(root, '["ports", "model"]')
    plugin_imports(root, "from core.model import Thing")
    report = check_workspace(open_workspace(root))
    assert [p.kind for p in report.between.problems] == ["not_allowed"]


def test_a_qualified_grant_naming_an_unpublished_component_is_an_error(tmp_path):
    root = _prepare_workspace(tmp_path, allowed={"core": (), "plugin": ("core.model",)})
    core_rules(root, '["ports"]')
    plugin_imports(root, "from core.ports import Port")
    with pytest.raises(ConfigError, match=r"core\.model"):
        check_workspace(open_workspace(root))


def kinds(report) -> list[tuple[str, tuple[str, ...]]]:
    return [(p.kind, p.components) for p in report.problems]


def test_a_qualified_forbidden_target_fires_on_the_component_it_names(tmp_path):
    root = _prepare_workspace(
        tmp_path,
        allowed={"core": (), "plugin": ("core",)},
        forbidden=[{"from": "plugin", "to": "core.model"}],
    )
    plugin_imports(root, "from core.model import Thing")

    report = check_workspace(open_workspace(root))

    assert kinds(report.between) == [("forbidden", ("plugin", "core.model"))]
    assert report.between.problems[0].rule == "archview.workspace.forbidden"
    assert report.failed


def test_a_qualified_forbidden_target_leaves_the_rest_of_the_package_alone(tmp_path):
    root = _prepare_workspace(
        tmp_path,
        allowed={"core": (), "plugin": ("core",)},
        forbidden=[{"from": "plugin", "to": "core.model"}],
    )
    plugin_imports(root, "from core.ports import Port")

    assert not check_workspace(open_workspace(root)).failed


def test_a_qualified_forbidden_source_fires_only_on_that_part(tmp_path):
    root = _prepare_workspace(
        tmp_path,
        allowed={"core": (), "plugin": ("core",)},
        forbidden=[{"from": "plugin.adapter", "to": "core"}],
    )
    plugin_imports(root, "from core.ports import Port")
    (root / "plugin" / "src" / "plugin" / "other.py").write_text("from core.model import Thing\n")

    report = check_workspace(open_workspace(root))

    assert kinds(report.between) == [("forbidden", ("plugin.adapter", "core"))]
    assert [i.file for i in report.between.problems[0].imports] == ["src/plugin/adapter.py"]


def test_an_import_a_qualified_rule_forbids_is_not_also_a_violation(tmp_path):
    root = _prepare_workspace(
        tmp_path,
        allowed={"core": (), "plugin": ()},
        forbidden=[{"from": "plugin", "to": "core.model"}],
    )
    plugin_imports(root, "from core.model import Thing")

    report = check_workspace(open_workspace(root))

    assert kinds(report.between) == [("forbidden", ("plugin", "core.model"))]


def test_a_qualified_forbidden_rule_still_counts_its_imports_in_a_cycle(tmp_path):
    root = _prepare_workspace(
        tmp_path,
        allowed={"core": ("plugin",), "plugin": ("core",)},
        forbidden=[{"from": "plugin", "to": "core.ports"}],
    )
    (root / "core" / "src" / "core" / "uses_plugin.py").write_text("from plugin import Adapter\n")

    report = check_workspace(open_workspace(root))

    assert ("cycle", ("core", "plugin")) in kinds(report.between)
    assert ("forbidden", ("plugin", "core.ports")) in kinds(report.between)


@pytest.mark.parametrize(
    ("rule", "message"),
    [
        ({"from": "plugin", "to": "nope.model"}, "'nope' is not a package of the workspace"),
        ({"from": "plugin", "to": "core.modle"}, "core has no component 'modle'"),
        ({"from": "plugin.adaptor", "to": "core"}, "plugin has no component 'adaptor'"),
    ],
)
def test_a_qualified_forbidden_name_that_places_nowhere_is_a_config_error(tmp_path, rule, message):
    root = _prepare_workspace(tmp_path, allowed={"core": (), "plugin": ("core",)}, forbidden=[rule])

    with pytest.raises(ConfigError, match=message):
        check_workspace(open_workspace(root))


def test_a_qualified_grant_that_places_nowhere_is_a_config_error(tmp_path):
    root = _prepare_workspace(tmp_path, allowed={"core": (), "plugin": ("core.modle",)})

    with pytest.raises(
        ConfigError,
        match=r"\[archview\.workspace\.allowed\.plugin\] names 'core\.modle', but core has "
        r"no component 'modle'; it has: model, ports",
    ):
        check_workspace(open_workspace(root))


@pytest.mark.parametrize(
    ("source", "target"),
    [
        ("core.model", "core.ports"),
        ("core", "core.ports"),
        ("core.ports", "core"),
        ("core", "core"),
    ],
)
def test_a_forbidden_rule_inside_one_package_is_a_config_error(tmp_path, source, target):
    """The rules between packages see no import inside one (ADR 0037)."""
    root = _prepare_workspace(
        tmp_path,
        allowed={"core": (), "plugin": ("core",)},
        forbidden=[{"from": source, "to": target}],
    )

    with pytest.raises(ConfigError) as error:
        check_workspace(open_workspace(root))

    message = str(error.value)
    assert message.startswith("archview.toml: [[archview.workspace.forbidden]] ")
    assert f"from = {source!r}, to = {target!r}" in message
    assert "both ends are in core" in message
    assert "core's own rules file" in message


def test_a_package_granted_a_part_of_itself_is_a_config_error(tmp_path):
    root = _prepare_workspace(tmp_path, allowed={"core": ("core.ports",), "plugin": ("core",)})

    with pytest.raises(
        ConfigError, match=r"\[archview\.workspace\.allowed\.core\] .*'core\.ports'"
    ):
        check_workspace(open_workspace(root))


def test_a_forbidden_rule_naming_no_package_says_it_cannot_fire(tmp_path):
    ws = workspace_with(
        tmp_path,
        allowed={"core": (), "plugin": ("core",)},
        forbidden=[{"from": "plugin", "to": "requests"}],
    )

    report = check_workspace(ws)

    assert [(w.kind, w.message) for w in report.between.warnings] == [
        (
            "unknown_component",
            "[[archview.workspace.forbidden]] to names 'requests', which is not a package of "
            "the workspace; the rules between packages see only imports between them",
        )
    ]


def test_the_private_hint_names_what_the_package_publishes(tmp_path):
    """An agent reading the report learns the contract without opening another file."""
    root = _prepare_workspace(tmp_path, allowed={"core": (), "plugin": ("core",)})
    core_rules(root, '["ports"]')
    plugin_imports(root, "from core.model import Thing")
    problem = check_workspace(open_workspace(root)).between.problems[0]
    assert "core.ports" in problem.hint


def test_a_qualified_grant_permits_the_component_it_names(tmp_path):
    """The other half of narrowing: what it grants must actually be granted."""
    root = _prepare_workspace(tmp_path, allowed={"core": (), "plugin": ("core.ports",)})
    core_rules(root, '["ports", "model"]')
    plugin_imports(root, "from core.ports import Port")
    assert not check_workspace(open_workspace(root)).failed


def test_public_does_not_warn_for_a_package_inside_a_workspace(tmp_path):
    """The `has no effect here` notice is for a standalone repo, not a workspace member."""
    root = _prepare_workspace(tmp_path, allowed={"core": (), "plugin": ("core",)})
    core_rules(root, '["ports"]')
    plugin_imports(root, "from core.ports import Port")
    report = check_workspace(open_workspace(root))
    warnings = [w for _, r in report.packages for w in r.warnings if w.kind == "public_ignored"]
    assert warnings == []


def published_view(tmp_path: Path, statement: str):
    """A workspace where core publishes `ports` only, and plugin imports `statement`."""
    root = _prepare_workspace(tmp_path, allowed={"core": (), "plugin": ("core",)})
    core_rules(root, '["ports"]')
    plugin_imports(root, statement)
    return workspace_view(open_workspace(root))


def test_a_public_component_becomes_a_child_node(tmp_path):
    view = published_view(tmp_path, "from core.ports import Port")
    by_id = {n.id: n for n in view.nodes}
    assert by_id["core.ports"].parent == "core"
    assert by_id["core.ports"].name == "ports"
    assert by_id["core"].parent is None


def test_a_legal_edge_lands_on_the_public_component(tmp_path):
    view = published_view(tmp_path, "from core.ports import Port")
    assert ("plugin", "core.ports") in [(e.source, e.target) for e in view.edges]


def test_an_edge_to_a_private_component_lands_on_the_package(tmp_path):
    """It visibly bypasses the ports - which is the point of drawing them."""
    view = published_view(tmp_path, "from core.model import Thing")
    assert ("plugin", "core") in [(e.source, e.target) for e in view.edges]


def edge_marks(view) -> dict[tuple[str, str], tuple[bool, bool, bool]]:
    """Whether each line is in a cycle, points up, and is a main line."""
    return {(e.source, e.target): (e.in_cycle, e.against, e.main) for e in view.edges}


def rows(view) -> dict[str, int]:
    return {n.id: n.layer for n in view.nodes}


def test_a_red_line_may_land_on_a_published_component(tmp_path):
    """Its package is what is in the cycle, so the line is marked as its package's line."""
    root = _prepare_workspace(tmp_path, allowed={"core": (), "plugin": ("core",)})
    core_rules(root, '["ports"]')
    plugin_imports(root, "from core.ports import Port\nfrom core.ports import Port as P")
    (root / "core" / "src" / "core" / "uses_plugin.py").write_text("from plugin import Adapter\n")

    view = workspace_view(open_workspace(root))

    assert edge_marks(view) == {
        ("core", "plugin"): (True, True, False),
        ("plugin", "core.ports"): (True, False, True),
    }
    assert rows(view) == {"plugin": 0, "core": 1, "core.ports": 1}


def test_the_line_against_the_flow_may_be_the_one_to_a_published_component(tmp_path):
    root = _prepare_workspace(tmp_path, allowed={"core": (), "plugin": ("core",)})
    core_rules(root, '["ports"]')
    plugin_imports(root, "from core.ports import Port")
    (root / "core" / "src" / "core" / "uses_plugin.py").write_text(
        "from plugin import Adapter\nfrom plugin import adapter\n"
    )

    view = workspace_view(open_workspace(root))

    assert edge_marks(view) == {
        ("core", "plugin"): (True, False, True),
        ("plugin", "core.ports"): (True, True, False),
    }
    assert rows(view) == {"core": 0, "core.ports": 0, "plugin": 1}


def test_dot_draws_a_published_component_inside_its_packages_box(tmp_path):
    lines = to_dot(published_view(tmp_path, "from core.ports import Port")).splitlines()

    start = lines.index('  subgraph "cluster_core" {')
    box = lines[start + 1 : lines.index("  }", start)]
    assert [line.split('"')[1] for line in box if "[label=" in line] == ["core", "core.ports"]
    assert any(line.startswith('  "plugin" -> "core.ports" ') for line in lines)
    assert not any("cluster_plugin" in line for line in lines)


def test_mermaid_draws_a_published_component_inside_its_packages_box(tmp_path):
    lines = to_mermaid(published_view(tmp_path, "from core.ports import Port")).splitlines()

    start = lines.index('  subgraph sg_n_core[" "]')
    assert lines[start + 1 : start + 4] == [
        '    n_core["core<br/>3 modules"]',
        '    n_core_ports["ports"]',
        "  end",
    ]
    assert "  n_plugin -- 1 --> n_core_ports" in lines


def test_a_package_without_public_draws_as_one_node(tmp_path):
    root = _prepare_workspace(tmp_path, allowed={"core": (), "plugin": ("core",)})
    view = workspace_view(open_workspace(root))
    assert [n.id for n in view.nodes] == ["core", "plugin"]
    assert all(n.parent is None for n in view.nodes)


def _ts_copy(tmp_path: Path, index: str, public: str | None = None) -> Path:
    """A ts-workspace copy whose web/index.ts is `index`. symlinks=True keeps the
    fixture's node_modules link, without which the TypeScript compiler is not found."""
    root = tmp_path / "ts"
    shutil.copytree(TS_FIXTURE, root, symlinks=True)
    # The fixture's node_modules is a *relative* symlink to the ts-sample fixture's,
    # which does not resolve from a temp copy; re-point it at the real one.
    link = root / "node_modules"
    link.unlink()
    link.symlink_to((TS_FIXTURE / "node_modules").resolve())
    (root / "web" / "src" / "index.ts").write_text(index)
    if public is not None:
        (root / "core" / "archview.toml").write_text(
            '[archview]\nlanguage = "typescript"\npublic = ' + public + "\n"
        )
    return root


@requires_typescript
def test_a_typescript_relative_import_is_attributed_to_a_component(tmp_path):
    root = _ts_copy(
        tmp_path, 'import { Widget } from "../../core/src/index";\nexport const a = Widget;\n'
    )
    edges = cross_edges(open_workspace(root))
    assert [t for _, t in edges.by_component] == ["core.index.ts"]
    assert edges.unplaced == ()


@requires_typescript
def test_a_bare_npm_name_is_placed_when_tsconfig_maps_it(tmp_path):
    """A real monorepo maps its siblings with tsconfig `paths`, so tsc resolves the
    npm name to a real file and archview can say which component it reached."""
    root = _ts_copy(tmp_path, 'import { helper } from "@fixture/core";\nexport const a = helper;\n')
    edges = cross_edges(open_workspace(root))
    assert [t for _, t in edges.by_component] == ["core.index.ts"]
    assert edges.unplaced == ()


@requires_typescript
def test_an_import_tsc_cannot_resolve_is_reported_not_ignored(tmp_path):
    """An unresolvable specifier still reaches the sibling by name, but we cannot say
    which part of it - so it is reported rather than quietly treated as public."""
    root = _ts_copy(tmp_path, 'import { x } from "core/missing";\nexport const a = x;\n')
    edges = cross_edges(open_workspace(root))
    assert edges.by_component == {}
    assert len(edges.unplaced) == 1


@requires_typescript
def test_an_unplaced_import_becomes_a_workspace_warning(tmp_path):
    """The cross-package report carried no warnings at all until now (ADR 0012)."""
    root = _ts_copy(tmp_path, 'import { x } from "core/missing";\nexport const a = x;\n')
    report = check_workspace(open_workspace(root))
    assert [w.kind for w in report.between.warnings] == ["unplaced_import"]
    assert "index.ts" in report.between.warnings[0].message


TS_OTHER = 'import { x } from "../../core/src/other";\nexport const y = x;\n'


def _ts_with_other(tmp_path: Path, public: str | None) -> Path:
    """A ts-workspace copy whose core has a second file, `other.ts`, that web imports."""
    root = _ts_copy(tmp_path, TS_OTHER, public)
    (root / "core" / "src" / "other.ts").write_text("export const x = 1;\n")
    return root


@requires_typescript
def test_a_typescript_import_of_an_unpublished_file_is_private(tmp_path):
    report = check_workspace(open_workspace(_ts_with_other(tmp_path, '["index.ts"]')))

    assert kinds(report.between) == [("private", ("web", "core.other.ts"))]


@requires_typescript
def test_a_typescript_import_of_a_published_file_lands_on_it(tmp_path):
    root = _ts_with_other(tmp_path, '["other.ts"]')

    view = workspace_view(open_workspace(root))

    assert not check_workspace(open_workspace(root)).failed
    assert ("web", "core/other.ts") in [(e.source, e.target) for e in view.edges]


@requires_typescript
def test_a_line_to_a_published_typescript_file_is_in_a_cycle_only_if_its_package_is(tmp_path):
    view = workspace_view(open_workspace(_ts_with_other(tmp_path, '["other.ts"]')))

    assert view.cycles == ()
    assert edge_marks(view) == {("web", "core/other.ts"): (False, False, True)}


@requires_typescript
def test_a_red_line_may_land_on_a_published_typescript_file(tmp_path):
    root = _ts_with_other(tmp_path, '["other.ts"]')
    (root / "web" / "src" / "second.ts").write_text(TS_OTHER)
    (root / "core" / "src" / "uses_web.ts").write_text(
        'import { y } from "../../web/src/index";\nexport const z = y;\n'
    )

    view = workspace_view(open_workspace(root))

    assert edge_marks(view) == {
        ("core", "web"): (True, True, False),
        ("web", "core/other.ts"): (True, False, True),
    }
    assert rows(view) == {"web": 0, "core": 1, "core/other.ts": 1}


@requires_typescript
def test_a_cycle_through_a_published_typescript_file_has_a_path(tmp_path):
    root = _ts_with_other(tmp_path, '["other.ts"]')
    (root / "core" / "src" / "uses_web.ts").write_text(
        'import { y } from "../../web/src/index";\nexport const z = y;\n'
    )

    found = workspace_cycles(open_workspace(root))

    assert [c.path for c in found] == [("core", "web", "core")]
    assert [s.imports[0].file for s in found[0].steps] == ["src/uses_web.ts", "src/index.ts"]


@requires_typescript
def test_a_typescript_qualified_forbidden_target_fires(tmp_path):
    root = _ts_with_other(tmp_path, None)
    rules = root / "archview.toml"
    rules.write_text(
        rules.read_text()
        + '\n[[archview.workspace.forbidden]]\nfrom = "web"\nto = "core.other.ts"\n'
    )

    report = check_workspace(open_workspace(root))

    assert kinds(report.between) == [("forbidden", ("web", "core.other.ts"))]


def test_a_config_with_no_file_behind_it_opens_its_packages_from_the_root(tmp_path):
    shutil.copytree(FIXTURE, tmp_path, dirs_exist_ok=True)
    (tmp_path / "archview.toml").unlink()

    ws = open_workspace(
        tmp_path, config=Config(workspace=WorkspaceRules(packages=("plugin", "core")))
    )

    assert [p.name for p in ws.packages] == ["core", "plugin"]
    assert ws.name == tmp_path.name


def test_any_package_may_be_the_source_of_a_rule_about_a_part(tmp_path):
    root = _prepare_workspace(tmp_path, forbidden=[{"from": "*", "to": "core.model"}])
    plugin_imports(root, "from core.model import Thing\nfrom core.ports import Port")

    [problem] = check_workspace(open_workspace(root)).between.problems

    assert (problem.kind, problem.components, problem.count) == (
        "forbidden",
        ("plugin", "core.model"),
        1,
    )
