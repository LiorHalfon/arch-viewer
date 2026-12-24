"""One file nobody can read is left out, and said to be, rather than stopping archview (A16)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from archview.cli import main
from archview.model.graph import ExtractionWarning
from archview.model.serialize import SCHEMA, model_to_dict
from archview.project import open_project
from archview.server.state import ViewerState

RULES = """\
[archview]
package = "shop"
{top}
[archview.allowed]
ok = ["other"]
old = []
other = []
"""


def shop(root: Path, **files: bytes) -> Path:
    files = {"__init__": b"", "ok": b"import shop.other\n", "other": b""} | files
    (root / "shop").mkdir()
    for name, text in files.items():
        (root / "shop" / f"{name}.py").write_bytes(text)
    return root


@pytest.fixture
def python_2(tmp_path):
    return shop(tmp_path, old=b"print 'python 2'\n")


@pytest.fixture
def latin(tmp_path):
    return shop(tmp_path, other=b"# caf\xe9\n")


@pytest.fixture
def ruled(python_2):
    (python_2 / "archview.toml").write_text(RULES.format(top=""))
    return python_2


def run(capsys, *argv) -> tuple[int, str, str]:
    code = main([str(a) for a in argv])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def imports(model) -> list[tuple[str, str]]:
    return [(i.importer, i.imported) for i in model.imports]


# ---------- the two ways a file cannot be read ----------


def test_a_syntax_error_costs_only_its_own_file(python_2):
    model = open_project(python_2).model

    assert [n.id for n in model.nodes] == ["shop", "shop.ok", "shop.old", "shop.other"]
    assert imports(model) == [("shop.ok", "shop.other")]
    assert model.warnings == (
        ExtractionWarning(
            kind="unreadable_file",
            module="shop.old",
            file="shop/old.py",
            line=1,
            text="print 'python 2'",
            target="not valid Python 3",
        ),
    )


def test_an_unreadable_file_defines_nothing_anyone_knows_of(tmp_path):
    """So abstractness leaves it out (ADR 0045); the warning is what says it was not read."""
    model = open_project(shop(tmp_path, __init__=b"print 'python 2'\n")).model

    assert [w.module for w in model.warnings] == ["shop"]
    assert next(n for n in model.nodes if n.id == "shop").definitions == 0


def test_a_byte_that_is_not_utf_8_costs_only_its_own_file(latin, capfd):
    """grimp stops on one. Up to 3.17 its Rust also printed a report of its own to stderr."""
    model = open_project(latin).model

    assert [n.id for n in model.nodes] == ["shop", "shop.ok", "shop.other"]
    assert imports(model) == [("shop.ok", "shop.other")]
    assert model.warnings == (
        ExtractionWarning(
            kind="unreadable_file",
            module="shop.other",
            file="shop/other.py",
            line=1,
            text="# caf\N{REPLACEMENT CHARACTER}",
            target="not UTF-8, and names no encoding that fits",
        ),
    )
    assert capfd.readouterr().err == ""


def test_the_warning_fits_the_model_schema(python_2):
    data = model_to_dict(open_project(python_2).model)

    assert data["warnings"]
    Draft202012Validator(json.loads(SCHEMA.read_text())).validate(data)


def test_an_unread_file_takes_its_place_among_the_other_warnings(tmp_path):
    dynamic = b"import importlib\nimportlib.import_module(name)\n"
    model = open_project(shop(tmp_path, ok=dynamic, old=b"print 1\n", other=dynamic)).model

    assert [(w.module, w.kind) for w in model.warnings] == [
        ("shop.ok", "dynamic_import"),
        ("shop.old", "unreadable_file"),
        ("shop.other", "dynamic_import"),
    ]


def test_nothing_is_said_of_what_an_unread_file_holds(tmp_path):
    """It parses once the bad byte is replaced, but the file is out as a whole."""
    source = b'import importlib\nimportlib.import_module("caf\xe9")\n'
    model = open_project(shop(tmp_path, other=source)).model

    assert [w.kind for w in model.warnings] == ["unreadable_file"]


# ---------- `check` ----------


def test_check_says_a_file_was_not_read(ruled, capsys):
    code, out, err = run(capsys, "check", ruled)

    assert code == 0
    assert out == (
        "warning: shop/old.py:1 print 'python 2': unreadable file (not valid Python 3), "
        "so its imports are not checked\n"
        "ok: shop, 3 components, no failing problems, but 1 file could not be read\n"
    )
    assert err == ""


def test_check_counts_the_files_it_did_not_read(ruled, capsys):
    (ruled / "shop" / "other.py").write_bytes(b"\xff\n")

    _, out, _ = run(capsys, "check", ruled)

    assert out.endswith("no failing problems, but 2 files could not be read\n")


def test_check_says_so_in_json(ruled, capsys):
    _, out, _ = run(capsys, "check", ruled, "--format", "json")

    assert [w["kind"] for w in json.loads(out)["warnings"]] == ["unreadable_file"]


def test_a_workspace_total_counts_them_too(tmp_path, capsys):
    root = tmp_path / "repo"
    for name in ("core", "plugin"):
        package = root / name / name
        package.mkdir(parents=True)
        (package / "__init__.py").touch()
        (package / "old.py").write_text("print 1\n")
        (package.parent / "archview.toml").write_text(
            f'[archview]\npackage = "{name}"\n[archview.allowed]\nold = []\n'
        )
    (root / "archview.toml").write_text(
        '[archview.workspace]\npackages = ["core", "plugin"]\n'
        "[archview.workspace.allowed]\ncore = []\nplugin = []\n"
    )

    code, out, _ = run(capsys, "check", root)
    _, _, err = run(capsys, "graph", root)

    assert code == 0
    assert out.endswith("2 packages, no failing problems, but 2 files could not be read\n")
    assert [line.split()[1] for line in err.splitlines()] == [
        "core/core/old.py:1",
        "plugin/plugin/old.py:1",
    ]


def test_a_workspace_member_without_rules_is_spoken_for(tmp_path, capsys):
    """It has no section of its own, and its imports of the others are not checked."""
    for name in ("core", "plugin"):
        package = tmp_path / name / name
        package.mkdir(parents=True)
        (package / "__init__.py").touch()
        (package / "old.py").write_text("print 1\n")
    (tmp_path / "archview.toml").write_text(
        '[archview.workspace]\npackages = ["core", "plugin"]\n'
        "[archview.workspace.allowed]\ncore = []\nplugin = []\n"
    )

    _, out, _ = run(capsys, "check", tmp_path)

    assert "  warning: core/core/old.py:1 print 1: unreadable file" in out
    assert out.endswith("no failing problems, but 2 files could not be read\n")


def test_an_excluded_file_is_not_mentioned(python_2, capsys):
    (python_2 / "archview.toml").write_text(RULES.format(top='exclude = ["shop/old.py"]'))

    _, out, _ = run(capsys, "check", python_2)

    assert "old.py" not in out
    assert out.endswith("no failing problems\n")


# ---------- every other command, and the viewer ----------

NOTE = (
    "archview: shop/old.py:1 could not be read (not valid Python 3), so its imports are missing: "
    "print 'python 2'\n"
)


@pytest.mark.parametrize(
    "argv",
    [
        ("graph", "{}"),
        ("graph", "{}", "--json"),
        ("cycles", "{}"),
        ("metrics", "{}"),
        ("deps", "shop.old", "{}"),
        ("rdeps", "shop.old", "{}"),
        ("why", "shop.ok", "shop.other", "{}"),
        ("init", "{}", "--stdout"),
        ("init", "{}", "--stdout", "--root", "shop.part"),
        ("check", "{}", "--update-baseline"),
    ],
    ids=" ".join,
)
def test_every_command_says_so_beside_its_output(ruled, capsys, argv):
    (ruled / "shop" / "part").mkdir()
    for name in ("__init__", "piece"):
        (ruled / "shop" / "part" / f"{name}.py").touch()
    rules = ruled / "archview.toml"
    rules.write_text(RULES.format(top='baseline = "baseline.json"\n'))
    if argv[0] == "init" and "--root" not in argv:
        rules.unlink()

    code, out, err = run(capsys, *(a.format(ruled) for a in argv))

    assert code == 0
    assert err == NOTE
    assert "could not be read" not in out


def test_serve_says_so_before_the_viewer_opens(python_2, capsys, monkeypatch):
    monkeypatch.setattr("uvicorn.run", lambda *args, **options: None)

    code, _, err = run(capsys, "serve", python_2, "--no-open")

    assert (code, err) == (0, NOTE)


def test_serve_says_so_for_every_package_of_a_workspace(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr("uvicorn.run", lambda *args, **options: None)
    for name in ("core", "plugin"):
        package = tmp_path / name / name
        package.mkdir(parents=True)
        (package / "__init__.py").touch()
        (package / "old.py").write_text("print 1\n")
    (tmp_path / "archview.toml").write_text('[archview.workspace]\npackages = ["core", "plugin"]\n')

    code, _, err = run(capsys, "serve", tmp_path, "--no-open")

    assert code == 0
    assert [line.split()[1] for line in err.splitlines()] == [
        "core/core/old.py:1",
        "plugin/plugin/old.py:1",
    ]


def test_a_hidden_test_file_is_not_mentioned(tmp_path, capsys):
    shop(tmp_path, test_old=b"print 1\n")

    _, _, err = run(capsys, "graph", tmp_path, "--hide-tests")

    assert err == ""


def test_many_unread_files_are_counted_not_listed(tmp_path, capsys):
    shop(tmp_path, **{f"old{n}": b"print 1\n" for n in range(8)})

    _, _, err = run(capsys, "graph", tmp_path)

    lines = err.splitlines()
    assert [line.split()[1] for line in lines[:5]] == [f"shop/old{n}.py:1" for n in range(5)]
    assert lines[5:] == ["archview: and 3 more files could not be read"]


def test_the_viewer_lists_it(python_2):
    project = ViewerState(python_2).summary()

    assert [(w["kind"], w["file"], w["line"]) for w in project["warnings"]] == [
        ("unreadable_file", "shop/old.py", 1)
    ]
