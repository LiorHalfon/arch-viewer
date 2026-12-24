"""Adding a language takes an extractor and a description, and no other source file
(ADR 0047). "Notes" is a language that exists only here: a module is a `.note` file, and
each of its `use a.b.c` lines is an import.

It is like neither language archview reads. Its ids have dots and drop the extension, as
Python's do, but a folder has no file of its own, as in TypeScript.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from archview.cli import main
from archview.extract.errors import ExtractionError
from archview.extract.extractor import Extraction, Source
from archview.extract.registry import EXTRACTORS
from archview.model.filter import without_tests
from archview.model.graph import Import, Model, Node
from archview.model.language import LANGUAGES, Language
from archview.model.plan import apply_plan, parse_plan
from archview.project import open_project, project_report
from archview.server.state import ViewerState
from archview.workspace import check_workspace, open_workspace

NOTES = Language(
    name="notes",
    suffixes=(".note", ".book"),
    test_names=("**.trial_*",),
    marker="notes.txt",
    module_suffix=".note",
    stdlib=frozenset({"weather"}),
)

GARDEN = {
    "notes.txt": "garden",
    "garden/beds/soil.note": "",
    "garden/beds/trial_soil.note": "use garden.beds.soil\n",
    "garden/tools/spade.note": "use garden.beds.soil\nuse shop\n",
}


def read_notes(source: Source) -> Extraction:
    """The extractor: every `.note` file, its folders, and its `use` lines."""
    name = source.package or (source.repo / "notes.txt").read_text().strip()
    top = name.split(".")
    if not source.repo.joinpath(*top).is_dir():
        raise ExtractionError(f"no notebook {name!r} in {source.repo}")
    nodes = {name: Node(name, None, "package")}
    imports = []
    for path in sorted(source.repo.joinpath(*top).rglob("*.note")):
        file = path.relative_to(source.repo)
        parts = file.with_suffix("").parts
        for depth in range(len(top) + 1, len(parts)):
            folder = ".".join(parts[:depth])
            nodes[folder] = Node(folder, ".".join(parts[: depth - 1]), "package")
        module = ".".join(parts)
        nodes[module] = Node(module, ".".join(parts[:-1]), "module", file.as_posix())
        for line, text in enumerate(path.read_text().splitlines(), start=1):
            imports.append(_use(module, file.as_posix(), line, text, name))
    outside = {i.imported for i in imports} - nodes.keys()
    model = Model(
        project=name,
        nodes=(*sorted(nodes.values(), key=lambda n: n.id), *map(_external, sorted(outside))),
        imports=tuple(imports),
        language="notes",
    )
    return Extraction(model, known_as=frozenset({f"the-{name}"}))


def _use(module: str, file: str, line: int, text: str, name: str) -> Import:
    target = text.removeprefix("use ")
    inside = target.startswith(f"{name}.")
    return Import(module, target if inside else target.split(".")[0], file, line, text)


def _external(name: str) -> Node:
    return Node(name, None, "external")


@pytest.fixture(autouse=True)
def notes(monkeypatch):
    """The whole of what adding a language takes: an entry in each of the two tables."""
    monkeypatch.setitem(LANGUAGES, "notes", NOTES)
    monkeypatch.setitem(EXTRACTORS, "notes", read_notes)


def write(root: Path, files: dict[str, str]) -> Path:
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return root


@pytest.fixture
def garden(tmp_path) -> Path:
    return write(tmp_path / "repo", GARDEN)


def rules(garden: Path, text: str) -> None:
    (garden / "archview.toml").write_text(f'[archview]\npackage = "garden"\n{text}')


def test_the_file_that_marks_a_repo_opens_it_in_that_language(garden):
    project = open_project(garden)

    assert (project.package, project.model.language) == ("garden", "notes")
    assert project.source_root == garden


def test_graph_draws_it(garden, capsys):
    assert main(["graph", str(garden), "--json"]) == 0

    view = json.loads(capsys.readouterr().out)
    assert [n["name"] for n in view["nodes"]] == ["beds", "tools"]
    assert [(e["source"], e["target"]) for e in view["edges"]] == [("garden.tools", "garden.beds")]


def test_check_holds_it_to_its_rules(garden, capsys):
    rules(garden, "[archview.allowed]\nbeds = []\ntools = ['beds']\n")
    assert main(["check", str(garden)]) == 0

    rules(garden, "[archview.allowed]\nbeds = []\ntools = []\n")
    assert main(["check", str(garden)]) == 1
    assert "garden/tools/spade.note:1" in capsys.readouterr().out


def test_a_rules_file_can_name_the_language(garden, capsys):
    (garden / "notes.txt").unlink()
    rules(garden, 'language = "notes"\n')
    assert open_project(garden).model.language == "notes"

    rules(garden, 'language = "nots"\n')
    assert main(["check", str(garden)]) == 2
    assert "must be one of 'python', 'typescript', 'notes'" in capsys.readouterr().err


def test_the_command_line_can_name_the_language(garden, capsys):
    (garden / "notes.txt").unlink()
    assert main(["graph", str(garden), "--language", "notes", "--package", "garden"]) == 0
    assert "garden" in capsys.readouterr().out

    with pytest.raises(SystemExit):
        main(["graph", "--help"])
    shown = " ".join(capsys.readouterr().out.split())
    assert "typescript if tsconfig.json, notes if notes.txt" in shown


def test_a_rule_cannot_name_its_standard_library(garden, capsys):
    forbidden = "[[archview.forbidden]]\nfrom = 'tools'\nto = '{}'\n"
    rules(garden, 'language = "notes"\n' + forbidden.format("weather"))
    assert main(["check", str(garden)]) == 2
    assert "names 'weather', a stdlib module" in capsys.readouterr().err

    rules(garden, 'language = "notes"\n' + forbidden.format("queue"))  # Python's, not its own
    assert main(["check", str(garden)]) == 0


def test_init_writes_rules_that_pass(garden, capsys):
    assert main(["init", str(garden)]) == 0
    assert 'language = "notes"' in (garden / "archview.toml").read_text()

    (garden / "notes.txt").unlink()
    assert main(["check", str(garden)]) == 0


def test_an_extractors_error_is_one_sentence_for_the_user(garden, capsys):
    assert main(["graph", str(garden), "--package", "attic"]) == 2
    assert f"no notebook 'attic' in {garden}" in capsys.readouterr().err


def test_a_repo_with_no_code_is_told_what_archview_looks_for(tmp_path, capsys):
    assert main(["graph", str(tmp_path)]) == 2
    assert "and no tsconfig.json or notes.txt in" in capsys.readouterr().err


def test_a_python_file_at_its_root_does_not_make_it_a_python_package(garden):
    (garden / "__init__.py").write_text("")
    assert open_project(garden).repo == garden


def test_hide_tests_knows_its_tests(garden):
    model = open_project(garden).model
    hidden = {n.id for n in model.nodes} - {n.id for n in without_tests(model).nodes}
    assert hidden == {"garden.beds.trial_soil"}


def test_a_planned_component_gets_the_file_it_will_have(garden):
    plan = '[[component]]\nid = "garden.shed"\n[[component]]\nid = "garden.shed.lock"\n'
    plan += '[[component]]\nid = "garden.tools.rake"\n'
    model = apply_plan(open_project(garden).model, parse_plan(plan, "plan.toml")).model

    files = {n.id: n.file for n in model.nodes}
    assert files["garden.tools.rake"] == "garden/tools/rake.note"
    assert files["garden.shed"] is None  # a folder has no file of its own


def test_the_viewer_watches_its_files(garden):
    state = ViewerState(garden)
    before = state._signature()
    write(garden, {"garden/tools/readme.md": "not a source file"})
    assert state._signature() == before

    write(garden, {"garden/tools/index.book": ""})
    assert state._signature() != before


def test_a_rules_file_inside_a_package_is_checked(garden):
    rules(garden, "[archview.allowed]\nbeds = []\ntools = ['beds']\n")
    (garden / "garden/beds/archview.toml").write_text(
        "[archview.allowed]\nsoil = []\ntrial_soil = []\n"
    )
    report = project_report(open_project(garden))

    assert [shown for shown, _ in report.scopes] == ["garden/beds/archview.toml"]
    [problem] = report.scopes[0][1].problems
    assert problem.components == ("trial_soil", "soil")


def test_a_project_can_be_a_folder_inside_a_folder(tmp_path):
    """As `com.acme.shop` is in Java: the name is not the name of one folder."""
    write(
        tmp_path,
        {
            "notes.txt": "acme.garden",
            "acme/garden/beds/soil.note": "",
            "acme/garden/beds/seed.note": "use acme.garden.beds.soil\n",
            "acme/garden/beds/archview.toml": "[archview.allowed]\nseed = []\nsoil = []\n",
            "archview.toml": "[archview.allowed]\nbeds = []\n",
        },
    )
    [(shown, scope)] = project_report(open_project(tmp_path)).scopes
    assert shown == "acme/garden/beds/archview.toml"
    assert [p.components for p in scope.problems] == [("seed", "soil")]

    state = ViewerState(tmp_path)
    before = state._signature()
    write(tmp_path, {"acme/garden/beds/rain.note": ""})
    assert state._signature() != before


def test_a_source_root_that_gives_nothing_is_reported(garden):
    rules(garden, 'source_roots = ["garden", "attic"]\n')
    warnings = project_report(open_project(garden)).warnings
    assert ["'attic'" in w.message for w in warnings if w.kind == "empty_source_root"] == [True]


def test_a_workspace_knows_a_package_by_its_other_names(garden, tmp_path):
    write(tmp_path, {"other/notes.txt": "shed", "other/shed/door.note": "use the-garden\n"})
    (tmp_path / "archview.toml").write_text(
        '[archview.workspace]\npackages = ["other", "repo"]\n'
        "[archview.workspace.allowed]\ngarden = []\nshed = []\n"
    )
    report = check_workspace(open_workspace(tmp_path)).between
    assert [p.components for p in report.problems if p.fails] == [("shed", "garden")]
