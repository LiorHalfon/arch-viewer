import contextlib
import gzip
import json
import os
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

import pytest

from archview_hosted import bake as bake_module
from archview_hosted.bake import Map, bake
from archview_hosted.names import Repo
from archview_hosted.outcomes import NoMap
from archview_hosted.worker import run

REPO = Repo("o", "r")


@pytest.fixture
def scratch(tmp_path, monkeypatch):
    """Where bake makes its folders, so that a test can see none is left."""
    folder = tmp_path / "tmp"
    folder.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(folder))
    return folder


def package(root: Path, path: str, modules: dict[str, str | bytes]) -> None:
    for name, text in modules.items():
        file = root / path / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(text if isinstance(text, bytes) else text.encode())


def saved(made: Map) -> dict:
    return json.loads(gzip.decompress(made.data))


def stand_in(monkeypatch, tmp_path: Path, code: str) -> None:
    script = tmp_path / "stand_in.py"
    script.write_text(textwrap.dedent(code))
    monkeypatch.setattr(bake_module, "COMMAND", (sys.executable, "-I", str(script)))


def test_bakes_a_package_deep_in_a_repo(tmp_path, scratch):
    modules = {"__init__.py": "", "a.py": "import lc_core.b\n", "b.py": ""}
    package(tmp_path, "libs/core/lc_core", modules)
    made = bake(tmp_path, "libs/core/lc_core", REPO, "abc123")
    data = saved(made)
    assert (made.boxes, made.dependencies, made.files) == (2, 1, 3)
    assert data["raw"] == "https://raw.githubusercontent.com/o/r/abc123/"
    assert (data["about_title"], data["about_open"]) == ("About this map", False)
    assert data["answers"]["project"]["repo"] == "o/r"
    source = data["answers"]["source?module=lc_core.a"]
    assert source["file"] == "libs/core/lc_core/a.py"
    assert source["text"] is None
    assert not list(scratch.iterdir())


def test_the_same_input_gives_the_same_bytes(tmp_path):
    package(tmp_path, "p", {"__init__.py": "", "a.py": "import p\n"})
    assert bake(tmp_path, "p", REPO, "c").data == bake(tmp_path, "p", REPO, "c").data


@pytest.mark.parametrize("name", ["fastapi", "networkx", "grimp", "archview"])
def test_nothing_in_the_repo_runs(tmp_path, name):
    """Names of things installed here, or that archview itself uses, still give a map."""
    marker = tmp_path / "marker"
    code = f"open({str(marker)!r}, 'w').write('ran')\n"
    package(tmp_path, name, {"__init__.py": code, "applications.py": code})
    made = bake(tmp_path, name, REPO, "c")
    assert not marker.exists()
    assert f"source?module={name}.applications" in saved(made)["answers"]


def test_no_folder_of_ours_is_in_the_map(tmp_path, scratch):
    package(tmp_path, "p", {"__init__.py": "", "a.py": "import os\n"})
    text = gzip.decompress(bake(tmp_path, "p", REPO, "c").data).decode()
    assert str(scratch) not in text
    assert str(tmp_path) not in text
    assert str(Path.home()) not in text


def test_a_file_that_cannot_be_read_does_not_stop_the_map(tmp_path):
    package(
        tmp_path,
        "p",
        {"__init__.py": "", "old.py": "print 'hi'\n", "odd.py": b"x = '\xe9'\n", "ok.py": ""},
    )
    answers = saved(bake(tmp_path, "p", REPO, "c"))["answers"]
    assert {"p.old", "p.odd", "p.ok"} <= {k.split("=")[1] for k in answers if "source?" in k}
    warnings = answers["project"]["warnings"]
    assert sorted(w["module"] for w in warnings if w["kind"] == "unreadable_file") == [
        "p.odd",
        "p.old",
    ]


def test_an_oversized_file_is_listed(tmp_path):
    package(tmp_path, "libs/p", {"__init__.py": "", "big.py": ""})
    made = bake(tmp_path, "libs/p", REPO, "c", oversized=["libs/p/big.py"])
    warnings = saved(made)["answers"]["project"]["warnings"]
    assert [(w["module"], w["file"], w["target"]) for w in warnings] == [
        ("p.big", "libs/p/big.py", "larger than 2 MB")
    ]


def test_the_worker_sees_no_settings(tmp_path, monkeypatch):
    dump = tmp_path / "env.json"
    stand_in(
        monkeypatch,
        tmp_path,
        f"import json, os\njson.dump(dict(os.environ), open({str(dump)!r}, 'w'))\n",
    )
    monkeypatch.setenv("GITHUB_TOKEN", "secret")
    package(tmp_path, "p", {"__init__.py": ""})
    with pytest.raises(NoMap):  # the stand-in makes no map
        bake(tmp_path, "p", REPO, "c")
    env = json.loads(dump.read_text())
    system = {"LC_CTYPE", "__CF_USER_TEXT_ENCODING"}  # what the system adds on its own
    assert {k: v for k, v in env.items() if k not in system} == {
        "TMPDIR": env["TMPDIR"],
        "RAYON_NUM_THREADS": "2",
        "MALLOC_ARENA_MAX": "2",
    }


def test_too_slow_kills_the_process_and_leaves_nothing(tmp_path, monkeypatch, scratch):
    note = tmp_path / "pid"
    stand_in(
        monkeypatch,
        tmp_path,
        f"import os, time\nopen({str(note)!r}, 'w').write(str(os.getpid()))\ntime.sleep(60)\n",
    )
    package(tmp_path, "p", {"__init__.py": ""})
    with pytest.raises(NoMap) as raised:
        bake(tmp_path, "p", REPO, "c", timeout=1)
    assert raised.value.case == "failed"
    with pytest.raises(ProcessLookupError):
        os.kill(int(note.read_text()), 0)
    assert not list(scratch.iterdir())


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="macOS does not enforce it")
def test_too_much_memory(tmp_path, scratch):
    package(tmp_path, "p", {"__init__.py": ""})
    with pytest.raises(NoMap) as raised:
        bake(tmp_path, "p", REPO, "c", memory=50_000_000)
    assert raised.value.case == "failed"
    assert not list(scratch.iterdir())


def test_an_import_that_climbs_out_is_not_a_failure(tmp_path, scratch):
    """archview and grimp both cope with it, so it is a map like any other."""
    package(tmp_path, "p", {"__init__.py": "", "a.py": "from .... import x\n"})
    made = bake(tmp_path, "p", REPO, "c")
    assert "source?module=p.a" in saved(made)["answers"]
    assert not list(scratch.iterdir())


def test_a_map_over_ten_megabytes(tmp_path, monkeypatch, scratch):
    monkeypatch.setattr(bake_module, "MAX_MAP", 100)
    package(tmp_path, "p", {"__init__.py": "", "a.py": ""})
    with pytest.raises(NoMap) as raised:
        bake(tmp_path, "p", REPO, "c")
    assert (raised.value.case, raised.value.limit) == ("too_large", "map")
    assert not list(scratch.iterdir())


def test_a_noisy_failure_logs_only_its_last_bytes(tmp_path, monkeypatch, caplog):
    stand_in(
        monkeypatch,
        tmp_path,
        "import sys\nsys.stderr.write('x' * 100000 + 'THE END')\nsys.exit(3)\n",
    )
    package(tmp_path, "p", {"__init__.py": ""})
    with caplog.at_level("WARNING"), pytest.raises(NoMap) as raised:
        bake(tmp_path, "p", REPO, "c")
    assert "THE END" in caplog.text
    assert len(caplog.text) < 6000
    assert "x" not in str(raised.value)


def test_the_logged_tail_holds_no_control_characters(tmp_path, monkeypatch, caplog):
    stand_in(
        monkeypatch,
        tmp_path,
        "import sys\nsys.stderr.write('ok\\nINFO:forged line\\r\\x1b[2Jend\\x00')\nsys.exit(3)\n",
    )
    package(tmp_path, "p", {"__init__.py": ""})
    with caplog.at_level("WARNING"), pytest.raises(NoMap):
        bake(tmp_path, "p", REPO, "c")
    message = caplog.records[-1].getMessage()
    assert "forged line" in message
    assert not [char for char in message if ord(char) < 32 or 127 <= ord(char) < 160]


def test_worker_run_in_this_process(tmp_path):
    """Coverage cannot see into the subprocess, so run the worker's own function here."""
    package(tmp_path, "p", {"__init__.py": "", "a.py": "import p.b\n", "b.py": ""})
    request = {
        "package": "p", "prefix": "src/", "repo": "o/r", "oversized": [], "about": "hi",
        "about_title": "t", "raw": "r/", "memory": 1,
    }  # fmt: skip
    (tmp_path / "request.json").write_text(json.dumps(request))
    run(tmp_path)
    assert json.loads((tmp_path / "facts.json").read_text()) == {
        "boxes": 2, "dependencies": 1, "files": 3,
    }  # fmt: skip
    data = json.loads(gzip.decompress((tmp_path / "map.json.gz").read_bytes()))
    assert data["about"] == "hi"
    assert data["answers"]["source?module=p.a"]["file"] == "src/p/a.py"


def test_the_worker_script_runs_as_a_module(tmp_path):
    package(tmp_path, "p", {"__init__.py": ""})
    (tmp_path / "request.json").write_text(
        json.dumps({"package": "p", "prefix": "", "repo": "o/r", "oversized": [], "about": "",
                    "about_title": "t", "raw": "r/", "memory": 4_000_000_000})
    )  # fmt: skip
    done = subprocess.run([*bake_module.COMMAND, str(tmp_path)], capture_output=True)
    assert done.returncode == 0, done.stderr


def test_no_line_of_a_file_is_in_the_map(tmp_path):
    package(
        tmp_path,
        "p",
        {
            "__init__.py": "",
            "old.py": "password = 'hunter2' oops\nprint 'hi'\n",
            "odd.py": b"token = 'hunter3'\nx = 'hunter4\xe9'\n",
        },
    )
    made = bake(tmp_path, "p", REPO, "c")
    text = gzip.decompress(made.data).decode()
    assert "hunter" not in text
    warnings = saved(made)["answers"]["project"]["warnings"]
    assert {w["module"] for w in warnings if w["kind"] == "unreadable_file"} == {"p.old", "p.odd"}


def test_a_package_with_one_importable_module_is_a_single_file(tmp_path, caplog):
    package(tmp_path, "p", {"__init__.py": "", "scripts/run.py": "import os\n"})
    with caplog.at_level("WARNING"), pytest.raises(NoMap) as raised:
        bake(tmp_path, "p", REPO, "c")
    assert (raised.value.case, raised.value.files) == ("single_file", 1)
    assert not caplog.records


def test_a_package_named_like_the_standard_library_never_runs(tmp_path):
    # The code could only run while grimp builds the graph, which is before archview gives
    # up on a standard library name; the bake may end as NoMap, and still must not run it.
    marker = tmp_path / "marker"
    code = f"open({str(marker)!r}, 'a').write('ran')\n"
    package(tmp_path, "encodings", {"__init__.py": code, "cp1250.py": code, "aliases.py": code})
    with contextlib.suppress(NoMap):  # archview may treat it as the standard library
        bake(tmp_path, "encodings", REPO, "c")
    assert not marker.exists()
