"""The viewer's HTTP API (V1-V6, V9, V13)."""

import os
import re
import shutil
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from archkeep.server import state as viewer
from archkeep.server.app import create_app
from archkeep.server.state import NotFound, ViewerState, source_files
from tests.typescript_support import TS_SAMPLE, requires_typescript

FIXTURES = Path(__file__).parent / "fixtures"
WORKSPACE = FIXTURES / "workspace"


@pytest.fixture
def repo(tmp_path):
    shutil.copytree(FIXTURES / "sample", tmp_path / "sample")
    return tmp_path


@pytest.fixture
def workspace_repo(tmp_path):
    """A writable copy of the workspace fixture (core has rules, plugin does not)."""
    shutil.copytree(WORKSPACE, tmp_path, dirs_exist_ok=True)
    return tmp_path


def client_for(path):
    return TestClient(create_app(ViewerState(path)))


@pytest.fixture
def client(repo):
    return TestClient(create_app(ViewerState(repo)))


def test_serves_the_page_and_its_vendored_scripts(client):
    page = client.get("/")

    assert page.status_code == 200
    assert '<script type="module" src="ui/app.js"></script>' in page.text
    assert client.get("/ui/vendor/viz-global.js").status_code == 200
    assert '<link rel="icon" href="ui/icon.svg"' in page.text
    assert client.get("/ui/icon.svg").headers["content-type"].startswith("image/svg+xml")
    assert client.get("/ui/vendor/highlight.min.js").status_code == 200
    for module in ("layout.js", "draw.js"):
        served = client.get(f"/ui/{module}")
        assert served.status_code == 200
        assert "javascript" in served.headers["content-type"]


def test_summarises_the_project(client, repo):
    summary = client.get("/api/project").json()

    assert {k: summary[k] for k in ("project", "repo", "rules", "modules", "imports")} == {
        "project": "sample",
        "repo": repo.name,
        "rules": None,
        "modules": 11,
        "imports": 10,
    }
    assert [w["kind"] for w in summary["warnings"]] == ["dynamic_import"]


def test_the_top_view_carries_nodes_edges_cycles_and_dot(client):
    view = client.get("/api/view").json()

    assert view["root"] == "sample"
    assert view["parent"] is None
    assert [n["name"] for n in view["nodes"]] == ["api", "domain", "infra", "services"]
    assert all(n["has_children"] for n in view["nodes"])
    assert view["cycles"] == [["sample.infra", "sample.services"]]
    assert view["dot"].startswith('digraph "sample" {')


def test_marks_packages_with_a_cycle_inside(repo):
    (repo / "sample" / "infra" / "cache.py").write_text("from sample.infra import db\n")
    (repo / "sample" / "infra" / "db.py").write_text("from sample.infra import cache\n")
    client = TestClient(create_app(ViewerState(repo)))

    view = client.get("/api/view").json()

    assert [n["name"] for n in view["nodes"] if n["tangled"]] == ["infra"]
    assert 'class="package tangled' in view["dot"]


def test_drills_down_and_knows_the_way_back(client):
    view = client.get("/api/view", params={"root": "sample.infra"}).json()

    assert view["parent"] == "sample"
    assert [(n["name"], n["has_children"]) for n in view["nodes"]] == [
        ("cache", False),
        ("db", False),
    ]


def test_a_module_or_unknown_root_is_not_a_view(client):
    assert client.get("/api/view", params={"root": "sample.infra.db"}).status_code == 404
    assert client.get("/api/view", params={"root": "nope"}).status_code == 404


def test_unknown_package_error_names_the_repos_own_table(repo):
    """A plain (non-workspace) repo whose rules live under `[tool.archkeep]` must name
    that table in the "not a package" message, not a hardcoded "archkeep" (a review
    fix)."""
    (repo / "pyproject.toml").write_text('[tool.archkeep]\npackage = "sample"\n')
    state = ViewerState(repo)

    with pytest.raises(NotFound, match=r"\[tool\.archkeep\.workspace\]"):
        state.view(package="bogus")


def test_the_tree_nests_the_subtree_of_a_root_packages_first(client):
    tree = client.get("/api/tree").json()

    def shape(node):
        return (node["name"], node["kind"], [shape(c) for c in node["children"]])

    assert tree["id"] == "sample"
    assert tree["parent"] is None
    assert [shape(c) for c in tree["children"]] == [
        ("api", "package", [("routes", "module", [])]),
        ("domain", "package", [("model", "module", []), ("ports", "module", [])]),
        ("infra", "package", [("cache", "module", []), ("db", "module", [])]),
        ("services", "package", [("pricing", "module", [])]),
    ]


def test_the_tree_of_a_subpackage_knows_its_parent_and_flags(repo):
    (repo / "sample" / "infra" / "cache.py").write_text("from sample.infra import db\n")
    (repo / "sample" / "infra" / "db.py").write_text("from sample.infra import cache\n")
    (repo / "sample" / "infra" / "zz.py").write_text("")
    (repo / "sample" / "infra" / "sub").mkdir()
    (repo / "sample" / "infra" / "sub" / "__init__.py").write_text("")
    (repo / "sample" / "infra" / "sub" / "leaf.py").write_text("")
    client = TestClient(create_app(ViewerState(repo)))

    top = client.get("/api/tree").json()
    infra = client.get("/api/tree", params={"root": "sample.infra"}).json()

    assert [c["name"] for c in top["children"] if c["tangled"]] == ["infra"]
    assert infra["parent"] == "sample"
    assert [(c["name"], c["kind"]) for c in infra["children"]] == [
        ("sub", "package"),
        ("cache", "module"),
        ("db", "module"),
        ("zz", "module"),
    ]
    domain = client.get("/api/tree", params={"root": "sample.domain"}).json()
    assert [c["name"] for c in domain["children"] if c["abstract"]] == ["ports"]


def test_the_tree_can_hide_tests_and_rejects_unknown_roots(repo):
    (repo / "sample" / "tests").mkdir()
    (repo / "sample" / "tests" / "__init__.py").write_text("")
    (repo / "sample" / "tests" / "test_api.py").write_text("from sample.api import routes\n")
    client = TestClient(create_app(ViewerState(repo)))

    def names(**params):
        return [c["name"] for c in client.get("/api/tree", params=params).json()["children"]]

    assert "tests" in names()
    assert "tests" not in names(hide_tests=True)
    assert client.get("/api/tree", params={"root": "sample.infra.db"}).status_code == 404
    assert client.get("/api/tree", params={"root": "nope"}).status_code == 404


def test_serves_a_modules_source_with_its_project_imports(client):
    source = client.get("/api/source", params={"module": "sample.api.routes"}).json()

    assert source["file"] == "sample/api/routes.py"
    assert source["text"].startswith('"""Top of the stack')
    assert [(i["line"], i["imported"]) for i in source["imports"]] == [
        (8, "grimp"),
        (10, "sample.domain"),
        (14, "sample.infra.db"),
        (11, "sample.services.pricing"),
    ]


def test_only_serves_files_the_model_knows(client):
    assert client.get("/api/source", params={"module": "../../etc/passwd"}).status_code == 404


def test_reanalyze_picks_up_new_code(client, repo):
    (repo / "sample" / "reports").mkdir()
    (repo / "sample" / "reports" / "__init__.py").write_text("")
    (repo / "sample" / "reports" / "sales.py").write_text("from sample.api import routes\n")
    client.get("/api/view")

    summary = client.post("/api/reanalyze").json()
    view = client.get("/api/view").json()

    assert summary["modules"] == 13
    assert "reports" in [n["name"] for n in view["nodes"]]


def rules_with_one_violation(repo):
    from archkeep.cli import main

    main(["init", str(repo)])
    rules = repo / "archkeep.toml"
    rules.write_text(
        rules.read_text().replace(
            'api = ["domain", "infra", "services"]', 'api = ["domain", "infra"]'
        )
    )


def test_the_view_carries_the_zone_threshold(repo, capsys):
    from archkeep.cli import main

    assert client_for(repo).get("/api/view").json()["threshold"] == 0.3

    main(["init", str(repo)])
    rules = repo / "archkeep.toml"
    rules.write_text(rules.read_text() + "\n[archkeep.metrics]\nthreshold = 0.4\n")

    assert client_for(repo).get("/api/view").json()["threshold"] == 0.4
    assert client_for(WORKSPACE).get("/api/view").json()["threshold"] == 0.3


def test_marks_edges_and_imports_that_break_the_rules(repo, capsys):
    rules_with_one_violation(repo)
    client = TestClient(create_app(ViewerState(repo)))

    view = client.get("/api/view").json()
    summary = client.get("/api/project").json()

    broken = [(e["source"], e["target"]) for e in view["edges"] if e["violation"]]
    assert broken == [("sample.api", "sample.services")]
    assert 'class="violation"' in client.get("/api/export", params={"format": "dot"}).text
    assert (summary["rules"], summary["failing"]) == ("archkeep.toml", 1)


def test_shows_a_violating_outside_package_without_externals(repo, capsys):
    from archkeep.cli import main

    main(["init", str(repo)])
    rules = repo / "archkeep.toml"
    rules.write_text(rules.read_text() + "\n[archkeep.externals]\napi = []\n")
    client = TestClient(create_app(ViewerState(repo)))

    view = client.get("/api/view").json()

    assert "grimp" in [n["id"] for n in view["nodes"]]
    assert ("sample.api", "grimp") in [(e["source"], e["target"]) for e in view["edges"]]


def test_serves_the_check_report(repo, capsys):
    rules_with_one_violation(repo)
    client = TestClient(create_app(ViewerState(repo)))

    report = client.get("/api/check").json()

    assert [p["kind"] for p in report["problems"] if p["fails"]] == ["not_allowed"]
    assert "domain" in report["metrics"]


def test_check_is_not_found_without_rules(client):
    assert client.get("/api/check").status_code == 404


def test_exports_the_view_as_mermaid_or_dot(client):
    mermaid = client.get("/api/export", params={"format": "mermaid"})
    dot = client.get("/api/export", params={"format": "dot", "root": "sample.infra"})

    assert mermaid.text.startswith("%% archkeep: sample\nflowchart TB")
    assert dot.text.startswith('digraph "sample.infra"')
    assert client.get("/api/export", params={"format": "png"}).status_code == 404


def test_the_page_lays_out_the_main_lines_and_the_dot_export_has_every_line(repo, capsys):
    rules_with_one_violation(repo)
    client = client_for(repo)

    view = client.get("/api/view").json()
    export = client.get("/api/export", params={"format": "dot"}).text

    line = re.compile(r'^  "([^"]+)" -> "([^"]+)"', re.MULTILINE)
    every = [(e["source"], e["target"]) for e in view["edges"]]
    assert line.findall(view["dot"]) == [
        (e["source"], e["target"]) for e in view["edges"] if e["main"]
    ]
    assert line.findall(export) == every and len(every) > len(line.findall(view["dot"]))
    assert 'label="1"' in export and 'class="violation"' in export
    assert 'label="1"' not in view["dot"] and "violation" not in view["dot"]


def test_the_dot_export_is_written_once_and_only_when_asked_for(repo, monkeypatch):
    written = []
    to_dot = viewer.to_dot
    monkeypatch.setattr(viewer, "to_dot", lambda *a, **k: written.append(a) or to_dot(*a, **k))
    state = ViewerState(repo)

    state.view()
    state.export(None, "mermaid", False, False)
    assert written == []

    first = state.export(None, "dot", False, False)
    assert state.export(None, "dot", False, False) == first
    assert len(written) == 1


def test_views_can_show_externals_and_hide_tests(repo):
    (repo / "sample" / "tests").mkdir()
    (repo / "sample" / "tests" / "__init__.py").write_text("")
    (repo / "sample" / "tests" / "test_api.py").write_text("from sample.api import routes\n")
    client = TestClient(create_app(ViewerState(repo)))

    def names(**params):
        return [n["name"] for n in client.get("/api/view", params=params).json()["nodes"]]

    assert "tests" in names()
    assert "tests" not in names(hide_tests=True)
    assert "grimp" in names(externals=True)


def test_does_not_serve_files_outside_the_ui_folder(client):
    assert client.get("/ui/../server/app.py").status_code == 404
    assert client.get("/ui/%2e%2e/server/app.py").status_code == 404


def test_watch_reanalyzes_when_a_file_changes(repo):
    state = ViewerState(repo)
    state.watch(interval=0.05)
    first = state.generation

    time.sleep(0.2)
    (repo / "sample" / "api" / "views.py").write_text("from sample.domain import model\n")
    deadline = time.monotonic() + 5
    while state.generation == first and time.monotonic() < deadline:
        time.sleep(0.05)

    assert state.generation > first
    assert "sample.api.views" in {n.id for n in state.project.model.nodes}


def test_python_summary_carries_the_language_and_separator(client):
    summary = client.get("/api/project").json()

    assert (summary["language"], summary["separator"]) == ("python", ".")


def test_watching_lists_source_files_outside_node_modules_and_hidden_directories(tmp_path):
    for name in ("a.ts", "src/b.tsx", "node_modules/x/c.ts", ".git/d.ts", "README.md"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("")

    found = source_files(tmp_path, (".ts", ".tsx"))

    assert [p.relative_to(tmp_path).as_posix() for p in found] == ["a.ts", "src/b.tsx"]


@requires_typescript
def test_serves_a_typescript_project(tmp_path):
    repo = tmp_path / "ts-sample"
    shutil.copytree(TS_SAMPLE, repo, ignore=shutil.ignore_patterns("node_modules"))
    (repo / "node_modules").symlink_to(TS_SAMPLE / "node_modules")
    client = TestClient(create_app(ViewerState(repo)))

    summary = client.get("/api/project").json()
    view = client.get("/api/view").json()
    tree = client.get("/api/tree", params={"root": "ts-sample/domain"}).json()

    assert (summary["project"], summary["language"], summary["separator"]) == (
        "ts-sample",
        "typescript",
        "/",
    )
    assert [n["name"] for n in view["nodes"]] == [
        "app",
        "components",
        "domain",
        "services",
        "utils",
    ]
    assert [c["name"] for c in tree["children"]] == ["Repository.ts", "order.ts", "types.ts"]
    assert (
        client.get("/api/source", params={"module": "ts-sample/domain/order.ts"}).status_code == 200
    )


# ---------- workspace mode (ADR 0012) ----------


def test_the_api_returns_the_workspace_view_at_the_top():
    client = client_for(WORKSPACE)

    data = client.get("/api/view").json()

    assert sorted(n["id"] for n in data["nodes"]) == ["core", "plugin"]
    assert all(n["kind"] == "package" and n["has_children"] for n in data["nodes"])
    assert data["parent"] is None


def test_the_api_drills_into_a_package():
    client = client_for(WORKSPACE)

    data = client.get("/api/view", params={"package": "core", "root": "core"}).json()

    assert "core.ports" in [n["id"] for n in data["nodes"]]
    assert data["project"] == "core"
    assert data["separator"] == "."


def test_a_packages_own_root_points_back_to_the_workspace():
    client = client_for(WORKSPACE)

    data = client.get("/api/view", params={"package": "core", "root": "core"}).json()

    assert data["parent"] == "workspace"


def test_the_api_reads_a_source_file_from_a_package():
    client = client_for(WORKSPACE)

    body = client.get("/api/source", params={"package": "core", "module": "core.ports"}).json()

    assert "Port" in body["text"]
    assert body["file"].endswith("ports.py")


def test_the_workspace_top_level_reads_a_source_file_from_the_package_that_has_it():
    """The rules panel at the workspace top level lists imports from every package;
    clicking one asks for its source with no `package`, so the server finds the owner."""
    client = client_for(WORKSPACE)

    body = client.get("/api/source", params={"module": "plugin.adapter"}).json()

    assert body["module"] == "plugin.adapter"
    assert body["file"].endswith("adapter.py")
    assert client.get("/api/source", params={"module": "nope.x"}).status_code == 404


def test_a_single_package_repo_still_works(repo):
    client = client_for(repo)

    assert client.get("/api/view").json()["nodes"]


def test_an_unknown_package_is_not_found():
    client = client_for(WORKSPACE)

    assert client.get("/api/view", params={"package": "nope", "root": "nope"}).status_code == 404
    assert client.get("/api/source", params={"package": "nope", "module": "x"}).status_code == 404


def test_a_package_param_on_a_non_workspace_repo_is_not_found(client):
    assert (
        client.get("/api/view", params={"package": "sample", "root": "sample"}).status_code == 404
    )


def test_the_workspace_summary_lists_its_packages():
    client = client_for(WORKSPACE)

    summary = client.get("/api/project").json()

    assert summary["workspace"] is True
    assert summary["packages"] == ["core", "plugin"]
    assert summary["project"] == "workspace"


def test_the_api_checks_the_whole_workspace_and_one_package():
    client = client_for(WORKSPACE)

    top = client.get("/api/check").json()
    core = client.get("/api/check", params={"package": "core"}).json()

    assert top["workspace"] == "workspace"
    assert "core" in [p["package"] for p in top["packages"]]
    assert {"model", "ports"} <= core["metrics"].keys()
    assert client.get("/api/check", params={"package": "plugin"}).status_code == 404


def test_the_top_view_marks_a_cross_package_violation(workspace_repo):
    (workspace_repo / "archkeep.toml").write_text(
        '[archkeep.workspace]\npackages = ["core", "plugin"]\n\n'
        "[archkeep.workspace.allowed]\ncore = []\nplugin = []\n"
    )
    client = client_for(workspace_repo)

    view = client.get("/api/view").json()

    broken = [(e["source"], e["target"]) for e in view["edges"] if e["violation"]]
    assert ("plugin", "core") in broken
    assert 'class="violation"' in client.get("/api/export", params={"format": "dot"}).text
    assert "violation" not in view["dot"] and 'label="1"' not in view["dot"]


def test_a_workspace_members_violating_outside_package_shows_without_externals(workspace_repo):
    """Mirrors test_shows_a_violating_outside_package_without_externals, but for a
    workspace member: `_view`'s `keep = outside_targets(analysis.report)` must apply
    per package inside a workspace too, not only for a single-project repo."""
    from archkeep.cli import main

    main(["init", str(workspace_repo / "plugin")])
    rules = workspace_repo / "plugin" / "archkeep.toml"
    rules.write_text(rules.read_text() + "\n[archkeep.externals]\nadapter = []\n")
    client = client_for(workspace_repo)

    view = client.get("/api/view", params={"package": "plugin", "root": "plugin"}).json()

    assert "openai" in [n["id"] for n in view["nodes"]]
    assert ("plugin.adapter", "openai") in [(e["source"], e["target"]) for e in view["edges"]]


def test_watch_watches_every_package_directory(workspace_repo):
    import time

    state = ViewerState(workspace_repo)
    state.watch(interval=0.05)
    first = state.generation

    time.sleep(0.2)
    (workspace_repo / "plugin" / "src" / "plugin" / "extra.py").write_text("")
    deadline = time.monotonic() + 5
    while state.generation == first and time.monotonic() < deadline:
        time.sleep(0.05)

    assert state.generation > first
    view = state.view(root="plugin", package="plugin")
    assert "plugin.extra" in [n["id"] for n in view["nodes"]]


@pytest.fixture
def nested_repo(tmp_path):
    """A writable copy of the nested-rules fixture (`shop.services` has one failure)."""
    shutil.copytree(FIXTURES / "nested", tmp_path, dirs_exist_ok=True)
    return tmp_path


def test_a_nested_scope_counts_in_failing(nested_repo):
    summary = client_for(nested_repo).get("/api/project").json()

    assert summary["failing"] == 1


def test_a_nested_scope_marks_its_broken_edge_when_you_drill_in(nested_repo):
    view = client_for(nested_repo).get("/api/view", params={"root": "shop.services"}).json()

    broken = [(e["source"], e["target"]) for e in view["edges"] if e["violation"]]
    assert broken == [("shop.services.print", "shop.services.users")]


def test_check_carries_the_scopes(nested_repo):
    report = client_for(nested_repo).get("/api/check").json()

    assert report["scopes"][0]["project"] == "shop.services"


def test_watch_notices_a_nested_rules_file_appearing(nested_repo):
    state = ViewerState(nested_repo)
    before = state._signature()

    (nested_repo / "shop" / "api" / "archkeep.toml").write_text("[archkeep]\n")

    assert state._signature() != before


def test_watch_skips_a_dangling_symlink(nested_repo):
    """An editor lock file (Emacs's `.#routes.py`) is a symlink to nowhere; stat-ing it
    killed `serve --watch` at startup."""
    lock = nested_repo / "shop" / "api" / ".#routes.py"
    lock.symlink_to("someone@host.1234:1700000000")
    state = ViewerState(nested_repo)

    signature = state._signature()

    assert str(lock) not in [path for path, _ in signature]


def test_watch_notices_a_broken_nested_rules_file_being_fixed(nested_repo):
    rules = nested_repo / "shop" / "services" / "archkeep.toml"
    good = rules.read_text()
    rules.write_text("[archkeep\n")
    state = ViewerState(nested_repo)
    before = state._signature()

    rules.write_text(good)

    assert state._signature() != before


# A broken line names its rules and why they matter (ADR 0031)


def test_a_broken_line_names_its_rule_and_reason(repo, capsys):
    rules_with_one_violation(repo)
    rules = repo / "archkeep.toml"
    rules.write_text(
        rules.read_text() + "\n[archkeep.change_reason]\n"
        'api = "when the HTTP API changes"\nservices = "when the business changes"\n'
    )
    reason = (
        "api changes when the HTTP API changes.\n"
        "services changes when the business changes.\n"
        "With this import, api may have to change when the business changes."
    )

    view = client_for(repo).get("/api/view").json()

    by_pair = {(e["source"], e["target"]): e["rules"] for e in view["edges"]}
    assert by_pair[("sample.api", "sample.services")] == [
        {"rule": "archkeep.allowed.api", "reason": reason}
    ]
    assert all(r == [] for pair, r in by_pair.items() if pair != ("sample.api", "sample.services"))


def test_a_broken_line_without_a_reason_still_names_its_rule(repo, capsys):
    rules_with_one_violation(repo)

    view = client_for(repo).get("/api/view").json()

    [broken] = [e for e in view["edges"] if e["violation"]]
    assert broken["rules"] == [{"rule": "archkeep.allowed.api", "reason": None}]


def test_a_nested_scopes_broken_line_carries_its_reason(nested_repo):
    rules = nested_repo / "shop" / "services" / "archkeep.toml"
    rules.write_text(
        rules.read_text() + '\n[archkeep.change_reason]\nprint = "when the print layout changes"\n'
    )

    view = client_for(nested_repo).get("/api/view", params={"root": "shop.services"}).json()

    [broken] = [e for e in view["edges"] if e["violation"]]
    assert broken["rules"] == [
        {"rule": "archkeep.allowed.print", "reason": "print changes when the print layout changes."}
    ]


def test_the_top_view_names_a_cross_package_rule_and_reason(workspace_repo):
    (workspace_repo / "archkeep.toml").write_text(
        '[archkeep.workspace]\npackages = ["core", "plugin"]\n\n'
        "[archkeep.workspace.allowed]\ncore = []\nplugin = []\n\n"
        '[archkeep.workspace.change_reason]\nplugin = "when a plugin\'s host changes"\n'
    )

    view = client_for(workspace_repo).get("/api/view").json()

    rules = {(e["source"], e["target"]): e["rules"] for e in view["edges"]}
    assert rules[("plugin", "core")] == [
        {
            "rule": "archkeep.workspace.allowed.plugin",
            "reason": "plugin changes when a plugin's host changes.",
        }
    ]


def test_a_line_that_breaks_an_externals_rule_is_drawn_broken_with_its_why(repo, capsys):
    from archkeep.cli import main

    main(["init", str(repo)])
    rules = repo / "archkeep.toml"
    rules.write_text(
        rules.read_text() + "\n[archkeep.externals]\napi = []\n"
        '\n[archkeep.change_reason]\ngrimp = "when we replace the import graph library"\n'
    )

    view = client_for(repo).get("/api/view").json()

    [edge] = [e for e in view["edges"] if (e["source"], e["target"]) == ("sample.api", "grimp")]
    assert edge["violation"] is True
    assert edge["rules"] == [
        {
            "rule": "archkeep.externals.api",
            "reason": "grimp changes when we replace the import graph library.\n"
            "With this import, api may have to change when we replace the import graph library.",
        }
    ]


# A rule that follows indirect imports (ADR 0035)


@pytest.fixture
def chained_repo(tmp_path):
    """api imports billing twice over, and billing imports db, which api must not reach."""
    files = {
        "api/__init__.py": "",
        "api/routes.py": "from app.web import forms\n",
        "api/users.py": "from app.billing import invoice\n",
        "billing/__init__.py": "",
        "billing/invoice.py": "from app.db import session\n",
        "db/__init__.py": "",
        "db/session.py": "",
        "web/__init__.py": "",
        "web/forms.py": "from app.billing import invoice\n",
        "api/orders.py": "from app.web import forms\nfrom app.billing import invoice\n",
    }
    for name, text in {"__init__.py": "", **files}.items():
        path = tmp_path / "app" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    (tmp_path / "archkeep.toml").write_text(
        '[archkeep]\n[[archkeep.forbidden]]\nfrom = "api"\nto = "db"\nindirect = true\n'
        '[archkeep.change_reason]\ndb = "when the storage changes"\n'
    )
    return tmp_path


def test_the_line_that_starts_a_chain_is_broken_and_gives_the_shortest_chain(chained_repo):
    view = client_for(chained_repo).get("/api/view").json()

    broken = {(e["source"], e["target"]): e["rules"] for e in view["edges"] if e["violation"]}
    assert set(broken) == {("app.api", "app.billing"), ("app.api", "app.web")}
    [rule] = broken[("app.api", "app.web")]
    assert (rule["rule"], rule["from"], rule["to"]) == ("archkeep.forbidden", "api", "db")
    assert rule["chain"] == [
        "app.api.orders",
        "app.web.forms",
        "app.billing.invoice",
        "app.db.session",
    ]
    assert rule["reason"].startswith("db changes when the storage changes.")


def test_the_check_the_viewer_reads_lists_every_chain(chained_repo):
    [problem] = client_for(chained_repo).get("/api/check").json()["problems"]

    assert (problem["count"], len(problem["chains"])) == (4, 4)
    assert [c[0] for c in problem["chains"]] == problem["imports"]


def test_a_line_shows_a_chain_at_runtime_before_a_shorter_type_only_one(chained_repo):
    (chained_repo / "app" / "api" / "orders.py").write_text(
        "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n    from app.web import store\n"
    )
    (chained_repo / "app" / "web" / "store.py").write_text("from app.db import session\n")

    view = client_for(chained_repo).get("/api/view").json()

    [edge] = [e for e in view["edges"] if (e["source"], e["target"]) == ("app.api", "app.web")]
    assert edge["rules"][0]["chain"][0] == "app.api.routes"
    assert len(edge["rules"][0]["chain"]) == 4


# ---------- a workspace's own rules ----------


def workspace_rules(repo, text: str) -> None:
    (repo / "archkeep.toml").write_text(
        f'[archkeep.workspace]\npackages = ["core", "plugin"]\n{text}\n'
    )


def test_a_workspace_with_broken_rules_is_drawn_and_says_what_is_wrong(workspace_repo):
    workspace_rules(workspace_repo, '[archkeep.workspace.allowed]\nplugin = ["core.nope"]')
    client = client_for(workspace_repo)

    assert "core.nope" in client.get("/api/project").json()["rules_error"]
    assert [n["id"] for n in client.get("/api/view").json()["nodes"]] == ["core", "plugin"]
    refused = client.get("/api/check")
    assert refused.status_code == 404 and "core.nope" in refused.json()["detail"]


def test_the_workspace_top_level_has_no_file_tree():
    refused = client_for(WORKSPACE).get("/api/tree")

    assert refused.status_code == 404 and "pick a package" in refused.json()["detail"]


@pytest.mark.parametrize("changed", ["archkeep.toml", "known.json"])
def test_watch_notices_a_workspaces_rules_and_baseline_changing(workspace_repo, changed):
    (workspace_repo / "known.json").write_text('{"archkeep_baseline": 1, "entries": []}')
    workspace_rules(workspace_repo, 'baseline = "known.json"')
    state = ViewerState(workspace_repo)
    before = state._signature()

    os.utime(workspace_repo / changed, (1, 1))

    assert state._signature() != before


def test_watch_keeps_the_last_good_analysis_when_the_code_stops_opening(repo):
    state = ViewerState(repo)
    state.watch(interval=0.01)

    (repo / "archkeep.toml").write_text("[archkeep\n")
    (repo / "sample" / "api" / "views.py").write_text("")
    deadline = time.monotonic() + 5
    while state.error is None and time.monotonic() < deadline:
        time.sleep(0.01)

    assert state.error is not None and state.error.startswith("reanalysis failed: ")
    assert state.view()["root"] == "sample"
