"""Telling grimp where each package is, and what it says when it cannot read one."""

from __future__ import annotations

import os
import sys
import tempfile
from importlib.machinery import EXTENSION_SUFFIXES
from pathlib import Path

import pytest

from archview.extract.errors import ExtractionError
from archview.extract.import_graph import import_graph
from archview.extract.readable import Unread


def write(root: Path, name: str, text: str | bytes = "") -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text if isinstance(text, bytes) else text.encode())
    return path


def modules(root: Path, name: str) -> set[str]:
    graph, _ = import_graph({name: root})
    return {m for m in graph.modules if m.split(".")[0] == name}


def unread(root: Path, name: str = "app") -> tuple[Unread, ...]:
    return import_graph({name: root})[1]


def app(root: Path) -> Path:
    write(root, "app/__init__.py")
    write(root, "app/a.py", "from app import b\n")
    write(root, "app/b.py")
    return root


def test_a_compiled_package_is_read_from_its_sources(tmp_path):
    """An installed mypy has `__init__.cpython-313-darwin.so` beside `__init__.py`, and
    Python prefers the compiled one, which grimp refuses (`NotATopLevelModule`)."""
    write(app(tmp_path), f"app/__init__{EXTENSION_SUFFIXES[0]}", b"not really compiled")

    assert modules(tmp_path, "app") == {"app", "app.a", "app.b"}


def test_a_folder_named_like_an_installed_package_is_not_mistaken_for_it(tmp_path):
    """`click` is installed beside archview, and Python prefers it to a folder with no
    `__init__.py`: the viewer used to draw the installed one."""
    write(tmp_path, "click/main.py", "from click import other\n")
    write(tmp_path, "click/other.py")

    assert modules(tmp_path, "click") == {"click", "click.main", "click.other"}


@pytest.mark.parametrize("name", ["time", "json"])
def test_a_package_named_like_a_standard_module_is_found(tmp_path, name):
    write(tmp_path, f"{name}/__init__.py")
    write(tmp_path, f"{name}/clock.py")

    assert modules(tmp_path, name) == {name, f"{name}.clock"}


def test_the_import_system_is_left_as_it_was(tmp_path):
    before = list(sys.path), list(sys.meta_path), sys.modules["json"]

    write(tmp_path, "json/__init__.py")
    import_graph({"json": tmp_path})

    assert (sys.path, sys.meta_path, sys.modules["json"]) == before


# ---------- files nobody can read ----------


def test_a_file_that_is_not_valid_python_is_left_out(tmp_path):
    bad = write(app(tmp_path), "app/old.py", 'import os\nprint "hi"\n')

    graph, left_out = import_graph({"app": tmp_path})

    assert left_out == (Unread("app.old", bad, 2, 'print "hi"', "not valid Python 3"),)
    assert graph.find_modules_directly_imported_by("app.old") == set()
    assert graph.find_modules_directly_imported_by("app.a") == {"app.b"}


@pytest.mark.parametrize(
    ("text", "line", "quoted"),
    [
        (b"# caf\xe9\n", 1, "# caf\N{REPLACEMENT CHARACTER}"),
        (b'x = 1\r\n\r\ny = "\xe9"\r\n', 3, 'y = "\N{REPLACEMENT CHARACTER}"'),
        (b"\n# -*- coding: nonsense -*-\n", 2, "# -*- coding: nonsense -*-"),
        (b'# coding: ascii\nx = "\xc3\xa9"\n', 1, "# coding: ascii"),
        (b"# coding: zlib\nx = 1\n", 1, "# coding: zlib"),
        (b"\n# coding: undefined\n", 2, "# coding: undefined"),
        (b'# coding: unicode_escape\nx = "\\ud800"\n', 1, "# coding: unicode_escape"),
    ],
    ids=[
        "comment",
        "string",
        "no such encoding",
        "wrong encoding",
        "not a text encoding",
        "an encoding that always fails",
        "text that UTF-8 cannot hold",
    ],
)
def test_a_file_nobody_can_decode_is_left_out(tmp_path, capfd, text, line, quoted):
    """grimp stops on one. Up to 3.17 its Rust also printed a report of its own to stderr."""
    bad = write(app(tmp_path), "app/old.py", text)

    assert unread(tmp_path) == (
        Unread("app.old", bad, line, quoted, "not UTF-8, and names no encoding that fits"),
    )
    assert modules(tmp_path, "app") == {"app", "app.a", "app.b", "app.old"}
    assert capfd.readouterr().err == ""


def test_a_link_to_nowhere_is_left_out(tmp_path):
    bad = app(tmp_path) / "app" / "gone.py"
    bad.symlink_to("nowhere.py")

    assert unread(tmp_path) == (Unread("app.gone", bad, 1, "", "No such file or directory"),)
    assert "app.gone" in modules(tmp_path, "app")


@pytest.mark.skipif(os.name == "nt" or os.geteuid() == 0, reason="needs a file it may not read")
def test_a_file_we_may_not_open_is_left_out(tmp_path):
    bad = write(app(tmp_path), "app/secret.py")
    bad.chmod(0)

    assert unread(tmp_path) == (Unread("app.secret", bad, 1, "", "Permission denied"),)


def test_several_files_are_left_out_at_once(tmp_path):
    """One of them an `__init__.py`: what is beside it is still a part of the package."""
    write(app(tmp_path), "app/old.py", "print 1\n")
    write(tmp_path, "app/latin.py", b"\xe9\n")
    write(tmp_path, "app/sub/__init__.py", "x = (\n")
    write(tmp_path, "app/sub/c.py", "from app.sub import d\n")
    write(tmp_path, "app/sub/d.py", "print 2\n")

    graph, left_out = import_graph({"app": tmp_path})

    assert [u.module for u in left_out] == ["app.latin", "app.old", "app.sub", "app.sub.d"]
    assert graph.find_modules_directly_imported_by("app.sub.c") == {"app.sub.d"}
    assert "app.b" in graph.modules


def test_files_are_left_out_of_several_packages(tmp_path):
    write(app(tmp_path / "one"), "app/old.py", "print 1\n")
    write(tmp_path / "two", "tests/__init__.py")
    bad = write(tmp_path / "two", "tests/test_a.py", "from app import a\nprint 1\n")
    write(tmp_path / "two", "tests/test_b.py", "from app.a import b\n")

    graph, left_out = import_graph({"app": tmp_path / "one", "tests": tmp_path / "two"})

    assert [u.module for u in left_out] == ["app.old", "tests.test_a"]
    assert left_out[1].file == bad
    assert graph.find_modules_directly_imported_by("tests.test_b") == {"app.a"}


def test_leaving_a_file_out_changes_nothing_else(tmp_path):
    """Folders grimp draws without an `__init__.py`, or reaches twice through a link."""
    write(app(tmp_path), "app/real/__init__.py")
    write(tmp_path, "app/real/m.py", "import app.b\n")
    (tmp_path / "app" / "link").symlink_to("real")
    write(tmp_path, "spaces/inner/deep/m.py")
    before, spaces = modules(tmp_path, "app"), modules(tmp_path, "spaces")

    write(tmp_path, "app/old.py", "print 1\n")
    write(tmp_path, "spaces/inner/old.py", "print 1\n")

    assert "app.link.m" in before
    assert modules(tmp_path, "app") == before | {"app.old"}
    assert modules(tmp_path, "spaces") == spaces | {"spaces.inner.old"}


def test_a_broken_file_reached_twice_is_left_out_twice(tmp_path):
    write(app(tmp_path), "app/real/__init__.py")
    write(tmp_path, "app/real/m.py", b"\xe9\n")
    (tmp_path / "app" / "link").symlink_to("real")

    assert [u.module for u in unread(tmp_path)] == ["app.link.m", "app.real.m"]


def test_the_quoted_line_is_short_and_printable(tmp_path):
    write(app(tmp_path), "app/old.py", "x = 1\x00\x1b[31m" + "y" * 500 + "\n")

    assert unread(tmp_path)[0].text == "x = 1[31m" + "y" * 71


@pytest.fixture
def temp(tmp_path, monkeypatch):
    """The folder temporary files go to."""
    folder = tmp_path / "temp"
    folder.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(folder))
    return folder


def test_nothing_is_left_behind(tmp_path, temp):
    write(app(tmp_path / "repo"), "app/old.py", "print 1\n")
    before = sorted((tmp_path / "repo").rglob("*"))

    assert unread(tmp_path / "repo")
    assert list(temp.iterdir()) == []
    assert sorted((tmp_path / "repo").rglob("*")) == before


def test_code_that_can_be_read_needs_no_temporary_folder(tmp_path, temp):
    temp.rmdir()

    assert modules(app(tmp_path), "app") == {"app", "app.a", "app.b"}


def test_no_room_for_a_temporary_folder_is_one_sentence(tmp_path, temp):
    write(app(tmp_path), "app/old.py", "print 1\n")
    temp.rmdir()

    with pytest.raises(ExtractionError, match=r"^app/old.py cannot be left out: .*No such file"):
        import_graph({"app": tmp_path})


def test_files_are_copied_where_links_are_not_allowed(tmp_path, monkeypatch):
    """Windows lets only administrators and developers make a link."""
    write(app(tmp_path), "app/old.py", "print 1\n")

    def refuse(*args, **kwargs):
        raise OSError("A required privilege is not held by the client")

    monkeypatch.setattr(os, "symlink", refuse)

    graph, left_out = import_graph({"app": tmp_path})

    assert [u.module for u in left_out] == ["app.old"]
    assert graph.find_modules_directly_imported_by("app.a") == {"app.b"}


# ---------- encodings ----------


@pytest.mark.parametrize(
    "name",
    ["cp1252", "cp1255", "iso-8859-1", "iso_8859-1", "latin1", "latin-1", "Latin-1", "cp437"],
)
def test_a_file_in_another_encoding_is_read(tmp_path, capfd, name):
    """grimp knows some of these names and stops on the others."""
    source = f"# -*- coding: {name} -*-\n".encode() + b'x = "\xe9"\nfrom app import b\n'
    write(app(tmp_path), "app/old.py", source)

    graph, left_out = import_graph({"app": tmp_path})

    assert left_out == ()
    (found,) = graph.get_import_details(importer="app.old", imported="app.b")
    assert (found["line_number"], found["line_contents"]) == (3, "from app import b")
    assert capfd.readouterr().err == ""


@pytest.mark.parametrize("name", ["UTF-8", "UTF8", "utf_8", "utf-8-unix"])
def test_utf_8_may_be_spelled_in_other_ways(tmp_path, name):
    source = f"#!/usr/bin/env python\n# -*- coding: {name} -*-\nfrom app import b  # é\n"
    write(app(tmp_path), "app/old.py", source)

    graph, left_out = import_graph({"app": tmp_path})

    assert left_out == ()
    assert graph.find_modules_directly_imported_by("app.old") == {"app.b"}


def test_a_coding_line_python_does_not_read_as_one_is_read_all_the_same(tmp_path):
    """Below a line of code it is a comment like any other, though not for grimp."""
    write(app(tmp_path), "app/old.py", "from app import b\n# coding: latin-1 é\n")

    graph, left_out = import_graph({"app": tmp_path})

    assert left_out == ()
    assert graph.find_modules_directly_imported_by("app.old") == {"app.b"}


# ---------- imports that lead nowhere ----------


@pytest.mark.parametrize("dots", ["..", "...", "....", "....other"])
def test_a_relative_import_that_climbs_out_of_the_package_costs_only_itself(tmp_path, capfd, dots):
    """Python refuses one too. Up to 3.20 grimp drew an outside package with no name for
    two dots, and panicked on more without naming the file."""
    write(app(tmp_path), "app/a.py", f"from {dots} import x\nfrom app import b\n")

    graph, left_out = import_graph({"app": tmp_path})

    assert left_out == ()
    assert graph.modules == {"app", "app.a", "app.b"}
    assert graph.find_modules_directly_imported_by("app.a") == {"app.b"}
    assert capfd.readouterr().err == ""


# ---------- files that never matter, and everything else ----------


def test_files_grimp_never_reads_do_not_matter(tmp_path):
    """Template folders, a data folder without an `__init__`, and hidden files."""
    for name in ("{{cookiecutter.app}}/__init__.py", "data/latin.py", ".#a.py", "x.y.py"):
        write(app(tmp_path), f"app/{name}", b"# caf\xe9\n")

    assert modules(tmp_path, "app") == {"app", "app.a", "app.b"}


class PanicException(BaseException):
    """What a panic in grimp's Rust raises: not an `Exception`, and no module exports it."""


@pytest.mark.parametrize("error", [PanicException("boom"), ValueError("boom")], ids=repr)
def test_anything_else_grimp_stops_on_is_one_sentence(tmp_path, monkeypatch, error):
    def stop(*args, **options):
        raise error

    monkeypatch.setattr("grimp.build_graph", stop)

    with pytest.raises(ExtractionError) as stopped:
        import_graph({"app": app(tmp_path)})

    name = type(error).__name__
    assert str(stopped.value) == f"the imports of app could not be read: {name}: boom"
