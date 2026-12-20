"""Pointing archview at a package's own folder, or one inside it (ADR 0034)."""

from __future__ import annotations

import json
import socket
from pathlib import Path

import pytest

from archview.cli import main
from archview.project import ProjectError, open_project
from archview.server.state import ViewerState

RULES = '[archview]\npackage = "{}"\n[archview.allowed]\n'


def write(root: Path, files: dict[str, str]) -> Path:
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return root


SHOP = {
    "shop/__init__.py": "",
    "shop/app.py": "from shop.orders import pay\n",
    "shop/orders/__init__.py": "",
    "shop/orders/pay.py": "from ..users import model\n",
    "shop/orders/cart.py": "from . import pay\n",
    "shop/users/__init__.py": "",
    "shop/users/model.py": "",
}


@pytest.fixture
def flat(tmp_path):
    """`repo/shop`, the package beside the project's other files."""
    return write(tmp_path / "repo", SHOP)


@pytest.fixture
def src(tmp_path):
    """`repo/src/shop`."""
    return write(tmp_path / "repo", {f"src/{name}": text for name, text in SHOP.items()})


def run(capsys, *argv: str) -> tuple[int, str, str]:
    code = main([str(a) for a in argv])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def ids(project) -> set[str]:
    return {n.id for n in project.model.nodes if n.kind != "external"}


# ---------- the package's own folder ----------


def test_a_package_folder_is_read_as_that_package(flat):
    project = open_project(flat / "shop")

    assert project == open_project(flat)
    assert (project.repo, project.package, project.opened) == (flat, "shop", None)


def test_one_sub_package_is_not_mistaken_for_the_project(tmp_path):
    """starlette's folder holds one sub-package, and only `middleware` used to be drawn."""
    write(
        tmp_path,
        {
            "web/__init__.py": "",
            "web/routing.py": "from web.middleware import base\n",
            "web/middleware/__init__.py": "",
            "web/middleware/base.py": "",
        },
    )

    assert ids(open_project(tmp_path / "web")) == {
        "web",
        "web.routing",
        "web.middleware",
        "web.middleware.base",
    }


def test_a_package_folder_under_src_belongs_to_the_folder_above_src(src):
    project = open_project(src / "src" / "shop")

    assert project == open_project(src)
    assert project.repo == src


def test_a_package_folder_with_a_name_the_search_skips_is_read(tmp_path):
    write(tmp_path, {"tests/__init__.py": "", "tests/test_a.py": "", "shop/__init__.py": ""})

    assert ids(open_project(tmp_path / "tests")) == {"tests", "tests.test_a"}


def test_a_package_folder_is_python_whatever_is_beside_it(flat):
    (flat / "tsconfig.json").write_text("{}")

    assert open_project(flat / "shop").model.language == "python"


# ---------- a folder inside the package ----------


def test_a_folder_inside_a_package_opens_the_whole_package_there(flat):
    project = open_project(flat / "shop" / "orders")

    assert (project.repo, project.package, project.opened) == (flat, "shop", "shop.orders")
    assert project.model == open_project(flat).model


def test_graph_shows_the_folder_and_says_so(flat, capsys):
    code, out, err = run(capsys, "graph", flat / "shop" / "orders")

    assert code == 0
    assert out.startswith("shop.orders  2 children, 1 edge")
    assert err == (
        "archview: this folder is shop.orders, inside the package shop: all of shop is read "
        "and shop.orders is shown; --root shop shows the rest\n"
    )


def test_the_note_stays_out_of_the_json(flat, capsys):
    _, out, _ = run(capsys, "graph", flat / "shop" / "orders", "--json")

    assert json.loads(out)["root"] == "shop.orders"


def test_a_root_wins_over_the_folder(flat, capsys):
    _, out, err = run(capsys, "graph", flat / "shop" / "orders", "--root", "shop")

    assert out.startswith("shop  3 children")
    assert err == (
        "archview: this folder is shop.orders, inside the package shop: all of shop is read\n"
    )


def test_cycles_looks_below_the_folder(flat, capsys):
    (flat / "shop" / "app.py").write_text("from shop import orders\n")
    (flat / "shop" / "orders" / "__init__.py").write_text("from shop import app\n")

    _, whole, _ = run(capsys, "cycles", flat / "shop")
    code, below, _ = run(capsys, "cycles", flat / "shop" / "orders")

    assert "in shop:" in whole
    assert (code, below) == (0, "no cycles under shop.orders\n")


def test_queries_read_the_whole_package_from_a_folder_inside_it(flat, capsys):
    code, out, _ = run(capsys, "deps", "orders", flat / "shop" / "orders")

    assert code == 0
    assert "shop.users" in out


def test_the_viewer_opens_at_the_folder(flat, capsys, monkeypatch):
    monkeypatch.setattr("uvicorn.run", lambda *args, **options: None)

    _, whole, _ = run(capsys, "serve", flat / "shop", "--no-open")
    _, inside, err = run(capsys, "serve", flat / "shop" / "orders", "--no-open")

    assert "#" not in whole
    assert "/#/shop.orders  (Ctrl+C stops)" in inside
    assert "all of shop is read and the viewer opens at shop.orders" in err


def test_a_path_that_is_no_folder_is_named(flat, capsys):
    code, _, err = run(capsys, "graph", flat / "shop" / "app.py")

    assert code == 2
    assert "app.py is not a directory" in err


def test_the_viewer_watches_when_asked_and_moves_off_a_port_in_use(flat, capsys, monkeypatch):
    served = {}
    monkeypatch.setattr("uvicorn.run", lambda app, **options: served.update(options))
    monkeypatch.setattr(ViewerState, "watch", lambda state: served.update(watching=True))

    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        port = taken.getsockname()[1]
        run(capsys, "serve", flat, "--watch", "--port", str(port), "--no-open")

    assert served["watching"] is True
    assert served["port"] not in (0, port)


# ---------- rules ----------


def test_a_package_folder_is_checked_by_its_projects_rules(src, capsys):
    (src / "archview.toml").write_text(RULES.format("shop") + "app = []\norders = []\nusers = []\n")

    for folder in ("", "src/shop", "src/shop/orders"):
        code, out, _ = run(capsys, "check", src / folder)

        assert code == 1
        assert "orders -> users" in out


def test_init_writes_where_check_reads(src, capsys):
    """Not into the package folder, where `check .` at the repo would not find it."""
    code, out, _ = run(capsys, "init", src / "src" / "shop")

    assert (code, out) == (0, f"wrote {src / 'archview.toml'}\n")
    assert run(capsys, "check", src / "src" / "shop")[0] == 0
    assert run(capsys, "check", src)[0] == 0


def test_a_neighbours_rules_are_not_applied(flat, capsys):
    """`archview.toml` beside `tests/` rules `shop`, not the tests."""
    write(flat, {"tests/__init__.py": "", "tests/test_a.py": ""})
    rules = flat / "archview.toml"
    rules.write_text(RULES.format("shop") + "app = []\norders = []\nusers = []\n")

    assert open_project(flat / "tests").config_path is None
    for command in ("check", "init"):
        code, _, err = run(capsys, command, flat / "tests")

        assert code == 2
        assert err == (
            f"archview: the rules in {rules} are not about tests; "
            "keep its own in another file, named with --config\n"
        )


def test_a_nested_rules_file_does_not_make_its_folder_a_project(flat, capsys):
    (flat / "archview.toml").write_text(
        RULES.format("shop") + 'app = ["orders"]\norders = ["users"]\nusers = []\n'
    )
    nested = flat / "shop" / "orders" / "archview.toml"
    nested.write_text("[archview.allowed]\ncart = []\npay = []\n")

    code, out, _ = run(capsys, "check", flat / "shop" / "orders")

    assert code == 1
    assert "cart -> pay" in out


def test_a_workspace_member_can_be_a_package_folder(flat, capsys, monkeypatch):
    """The workspace's own rules file sits beside it, and is not the member's."""
    monkeypatch.setattr("uvicorn.run", lambda *args, **options: None)
    (flat / "archview.toml").write_text('[archview.workspace]\npackages = ["shop"]\n')

    _, drawn, _ = run(capsys, "graph", flat, "--package", "shop")
    code, served, err = run(capsys, "serve", flat, "--package", "shop", "--no-open")

    assert drawn.startswith("shop  3 children")
    assert (code, err) == (0, "")
    assert served.startswith("archview: shop (")


# ---------- a project folder that happens to have an `__init__.py` ----------


def stray(root: Path, **more: str) -> Path:
    files = {"__init__.py": "", "app/__init__.py": "", "app/a.py": "from app import b\n"}
    return write(root, {**files, "app/b.py": "", **more})


def test_a_project_folder_with_a_stray_init_still_finds_its_package(tmp_path):
    repo = stray(tmp_path / "repo", **{"pyproject.toml": ""})

    assert (open_project(repo).repo, open_project(repo).package) == (repo, "app")


def test_rules_in_a_folder_with_a_stray_init_still_hold(tmp_path):
    repo = stray(tmp_path / "repo", **{"archview.toml": RULES.format("app") + "a = []\nb = []\n"})

    assert (open_project(repo).repo, open_project(repo).package) == (repo, "app")


def test_naming_a_package_inside_a_package_folder_still_works(tmp_path):
    repo = stray(tmp_path / "repo")

    assert open_project(repo, "app").package == "app"


def test_a_project_folder_that_is_the_package_is_read(tmp_path, capsys):
    """A repo cloned straight into a package: an `__init__.py` beside its modules."""
    repo = write(
        tmp_path / "my-node",
        {".git/HEAD": "", "__init__.py": "from . import a\n", "a.py": "from . import b\n"},
    )
    (repo / "b.py").write_text("")

    project = open_project(repo)

    assert (project.repo, project.package) == (repo, "my-node")
    assert [(n.id, n.file) for n in project.model.nodes] == [
        ("my-node", "__init__.py"),
        ("my-node.a", "a.py"),
        ("my-node.b", "b.py"),
    ]
    assert run(capsys, "init", repo)[:2] == (0, f"wrote {repo / 'archview.toml'}\n")
    assert run(capsys, "check", repo)[0] == 0


# ---------- naming a package, and what cannot be read ----------


def test_a_package_the_search_skips_can_be_named(tmp_path):
    """pytest's code is in `_pytest`, beside a small public `pytest`."""
    write(
        tmp_path,
        {
            "src/pytest/__init__.py": "import _pytest\n",
            "src/_pytest/__init__.py": "",
            "src/_pytest/main.py": "",
        },
    )

    assert open_project(tmp_path).package == "pytest"
    assert ids(open_project(tmp_path, "_pytest")) == {"_pytest", "_pytest.main"}


def test_a_folder_with_nothing_to_read_says_what_was_looked_for(tmp_path):
    (tmp_path / "main.py").write_text("")

    with pytest.raises(ProjectError) as error:
        open_project(tmp_path)

    assert str(error.value) == (
        f"no Python package (a folder with .py files) and no tsconfig.json in {tmp_path}"
    )


@pytest.mark.parametrize("command", ["graph", "cycles", "serve", "metrics"])
def test_code_that_stops_the_analysis_is_one_sentence_and_exit_2(
    flat, capsys, monkeypatch, command
):
    def stop(*args, **options):
        raise ValueError("boom")

    monkeypatch.setattr("grimp.build_graph", stop)
    monkeypatch.setattr("uvicorn.run", lambda *args, **options: None)

    code, out, err = run(capsys, command, flat, *(["--no-open"] if command == "serve" else []))

    assert (code, out) == (2, "")
    assert err == "archview: the imports of shop could not be read: ValueError: boom\n"


def test_a_package_of_one_file_says_there_is_nothing_to_draw(tmp_path, capsys):
    write(tmp_path, {"one/__init__.py": "x = 1\n"})

    code, _, err = run(capsys, "graph", tmp_path)

    assert code == 2
    assert err == "archview: one is a single file, so there is nothing inside it to draw\n"
