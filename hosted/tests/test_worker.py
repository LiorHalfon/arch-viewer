from archview_hosted.worker import shape


def answers() -> dict:
    warning = {"kind": "dynamic_import", "module": "pkg.a", "file": "pkg/a.py", "line": 3}
    return {
        "project": {"repo": "tmpxyz", "project": "pkg", "modules": 1, "warnings": [warning]},
        "view?root=pkg": {
            "edges": [{"imports": [{"file": "pkg/a.py", "line": 1}, {"file": None}]}],
        },
        "source?module=pkg.a": {
            "module": "pkg.a",
            "file": "pkg/a.py",
            "text": "import os",
            "warnings": [warning],
        },
    }


def test_shape():
    shaped = shape(answers(), "libs/core/", "o/r", [])
    assert shaped["project"]["repo"] == "o/r"
    assert shaped["project"]["warnings"][0]["file"] == "libs/core/pkg/a.py"
    imports = shaped["view?root=pkg"]["edges"][0]["imports"]
    assert imports == [{"file": "libs/core/pkg/a.py", "line": 1}, {"file": None}]
    source = shaped["source?module=pkg.a"]
    assert source["file"] == "libs/core/pkg/a.py"
    assert source["warnings"][0]["file"] == "libs/core/pkg/a.py"
    assert source["text"] is None


def test_shape_lists_an_oversized_file_and_ignores_one_outside_the_package():
    shaped = shape(answers(), "libs/core/", "o/r", ["libs/core/pkg/a.py", "elsewhere/big.py"])
    added = shaped["project"]["warnings"][1]
    assert added == {
        "kind": "unreadable_file",
        "module": "pkg.a",
        "file": "libs/core/pkg/a.py",
        "line": 1,
        "text": "",
        "target": "larger than 2 MB",
    }
    assert shaped["source?module=pkg.a"]["warnings"][1] == added
    assert len(shaped["project"]["warnings"]) == 2


def test_shape_does_not_change_its_input():
    original = answers()
    shape(original, "x/", "o/r", [])
    assert original == answers()
