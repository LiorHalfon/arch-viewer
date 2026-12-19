"""Telling grimp where each package is, and what it says when it cannot read one."""

from __future__ import annotations

import sys
from importlib.machinery import EXTENSION_SUFFIXES
from pathlib import Path

import pytest

from archview.extract.errors import ExtractionError
from archview.extract.import_graph import import_graph


def write(root: Path, name: str, text: str | bytes = "") -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text if isinstance(text, bytes) else text.encode())
    return path


def modules(root: Path, name: str) -> set[str]:
    return {m for m in import_graph({name: root}).modules if m.split(".")[0] == name}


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


def test_a_file_that_is_not_valid_python_is_named(tmp_path):
    bad = write(app(tmp_path), "app/old.py", 'import os\nprint "hi"\n')

    with pytest.raises(ExtractionError) as error:
        import_graph({"app": tmp_path})

    assert str(error.value) == f'{bad}, line 2, is not valid Python 3: print "hi"'


@pytest.mark.parametrize(
    "text",
    [b"# caf\xe9\n", b'x = 1\n\ny = "\xe9"\n', b"# -*- coding: nonsense -*-\n"],
)
def test_a_file_nobody_can_decode_is_named(tmp_path, capfd, text):
    """grimp panics on one, in Rust, which prints its own report straight to stderr."""
    bad = write(app(tmp_path), "app/old.py", text)

    with pytest.raises(ExtractionError) as error:
        import_graph({"app": tmp_path})

    assert str(error.value) == f"{bad} is not UTF-8, and names no other encoding that fits"
    assert capfd.readouterr().err == ""


@pytest.mark.parametrize("name", ["cp1252", "cp1255", "iso-8859-1", "iso_8859-1", "latin1"])
def test_a_file_in_another_encoding_is_read(tmp_path, name):
    write(app(tmp_path), "app/old.py", f"# -*- coding: {name} -*-\n".encode() + b'x = "\xe9"\n')

    assert "app.old" in modules(tmp_path, "app")


def test_utf_8_may_be_spelled_in_capitals(tmp_path):
    write(app(tmp_path), "app/old.py", "# -*- coding: UTF8 -*-\n")

    assert "app.old" in modules(tmp_path, "app")


@pytest.mark.parametrize(
    ("name", "same"),
    [("latin-1", "iso-8859-1"), ("Latin-1", "iso-8859-1"), ("utf-8-unix", "utf-8")],
)
def test_an_encoding_name_only_python_knows_is_explained(tmp_path, capfd, name, same):
    bad = write(app(tmp_path), "app/old.py", f"# -*- coding: {name} -*-\n")

    with pytest.raises(ExtractionError) as error:
        import_graph({"app": tmp_path})

    assert str(error.value) == (
        f"{bad} calls its encoding {name}, a name archview cannot read; {same} is the same one"
    )
    assert capfd.readouterr().err == ""


def test_the_quoted_line_is_short_and_printable(tmp_path):
    write(app(tmp_path), "app/old.py", "x = 1\x00\x1b[31m" + "y" * 500 + "\n")

    with pytest.raises(ExtractionError) as error:
        import_graph({"app": tmp_path})

    quoted = str(error.value).partition("Python 3: ")[2]
    assert quoted == "x = 1[31m" + "y" * 71


def test_a_link_to_nowhere_is_named(tmp_path):
    bad = app(tmp_path) / "app" / "gone.py"
    bad.symlink_to("nowhere.py")

    with pytest.raises(ExtractionError) as error:
        import_graph({"app": tmp_path})

    assert str(error.value) == f"cannot read {bad}: No such file or directory"


def test_files_grimp_never_reads_do_not_matter(tmp_path):
    """Template folders, a data folder without an `__init__`, and hidden files."""
    for name in ("{{cookiecutter.app}}/__init__.py", "data/latin.py", ".#a.py", "x.y.py"):
        write(app(tmp_path), f"app/{name}", b"# caf\xe9\n")

    assert modules(tmp_path, "app") == {"app", "app.a", "app.b"}


def test_anything_else_grimp_stops_on_is_one_sentence(tmp_path):
    """A relative import that climbs out of the package makes grimp's Rust panic, and a
    panic is not even an `Exception`."""
    write(app(tmp_path), "app/a.py", "from .... import x\n")

    with pytest.raises(ExtractionError, match=r"^the imports of app could not be read: .+"):
        import_graph({"app": tmp_path})
