"""The TypeScript extractor's Python half: compiler facts turned into the model (ADR 0010)."""

import json

import pytest

from archview.extract import typescript
from archview.extract.errors import ExtractionError
from archview.extract.extractor import Source
from archview.extract.typescript import (
    Target,
    build_model,
    classify,
    find_source_root,
    read_typescript,
)


def fact(specifier, resolved=None, line=1, **flags):
    return {
        "specifier": specifier,
        "resolved": resolved,
        "line": line,
        "text": f'import x from "{specifier}";',
        "type_only": False,
        "lazy": False,
        "dynamic": False,
        "builtin": False,
        "alias": False,
        **flags,
    }


def facts(*files):
    """`files`: (path, imports) or (path, imports, (abstract, all) definitions)."""
    return {
        "files": [
            {"file": f[0], "imports": list(f[1]), "names": {"definitions": defined(*f[2:])}}
            for f in files
        ]
    }


def defined(counts=(0, 0)):
    abstract, total = counts
    return [definition(f"D{i}", abstract=i < abstract) for i in range(total)]


def definition(name, *bases, **flags):
    says = {"public": True, "abstract": False, "data": False, "behaves": False}
    return {"name": name, "bases": list(bases), **says, **flags}


def test_ids_keep_the_extension_and_directories_become_packages():
    m = build_model(
        facts(
            ("components/ui/Button.tsx", []), ("components/ui/Button.web.tsx", []), ("i18n.ts", [])
        ),
        "app",
    )

    assert (m.language, m.separator, m.project) == ("typescript", "/", "app")
    assert [(n.id, n.parent, n.kind, n.file) for n in m.nodes] == [
        ("app", None, "package", None),
        ("app/components", "app", "package", None),
        ("app/components/ui", "app/components", "package", None),
        ("app/components/ui/Button.tsx", "app/components/ui", "module", "components/ui/Button.tsx"),
        (
            "app/components/ui/Button.web.tsx",
            "app/components/ui",
            "module",
            "components/ui/Button.web.tsx",
        ),
        ("app/i18n.ts", "app", "module", "i18n.ts"),
    ]


def test_a_file_next_to_a_directory_of_the_same_name_does_not_clash():
    m = build_model(
        facts(("components/T/T.tsx", []), ("components/T/T/Fade.tsx", []), ("utils/x.ts", [])),
        "app",
    )

    assert {(n.id, n.kind) for n in m.nodes} >= {
        ("app/components/T/T", "package"),
        ("app/components/T/T.tsx", "module"),
    }


def test_the_one_top_level_directory_holding_every_file_is_the_source_root():
    m = build_model(facts(("src/a.ts", []), ("src/b/c.ts", [])), "hono")

    assert [(n.id, n.file) for n in m.nodes] == [
        ("hono", None),
        ("hono/a.ts", "src/a.ts"),
        ("hono/b", None),
        ("hono/b/c.ts", "src/b/c.ts"),
    ]
    assert find_source_root(["a.ts", "src/b.ts"]) == ""
    assert find_source_root(["src/a.ts", "lib/b.ts"]) == ""
    assert find_source_root([]) == ""


def test_root_config_files_are_left_out_before_the_source_root_is_chosen():
    m = build_model(facts(("vite.config.ts", []), ("src/a.ts", [])), "p")

    assert [n.id for n in m.nodes] == ["p", "p/a.ts"]


def test_a_file_outside_the_repo_is_never_a_module_and_never_the_source_root():
    m = build_model(
        facts(
            ("src/a.ts", [fact("../../core/src/x", resolved="../core/src/x.ts")]),
            ("../core/src/x.ts", []),
        ),
        "app",
    )

    assert [n.id for n in m.nodes] == ["app", "app/a.ts", "../core"]
    assert [(i.importer, i.imported) for i in m.imports] == [("app/a.ts", "../core")]


def test_a_given_source_root_drops_the_files_outside_it():
    m = build_model(
        facts(("src/a.ts", [fact("../scripts/x", resolved="scripts/x.ts")]), ("scripts/x.ts", [])),
        "p",
        source_root="src",
    )

    assert [n.id for n in m.nodes] == ["p", "p/a.ts"]
    assert m.imports == ()


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        (fact("@/utils/x", resolved="utils/x.ts"), Target("internal", "utils/x.ts")),
        (fact("../legacy.js", resolved="legacy.js"), Target("internal", "legacy.js")),
        (fact("./global", resolved="global.d.ts"), Target("drop")),
        (fact("./data.json", resolved="data.json"), Target("drop")),
        (fact("node:fs", builtin=True), Target("drop")),
        (fact("@/assets/icon.png", alias=True), Target("drop")),
        (fact("./missing"), Target("unresolved")),
        (fact("@/utils/missing", alias=True), Target("unresolved")),
        (fact(None, dynamic=True), Target("dynamic")),
        (fact("react"), Target("external", "react")),
        (fact("@expo/vector-icons/Ionicons"), Target("external", "@expo/vector-icons")),
        (
            fact("react", resolved="node_modules/@types/react/index.d.ts"),
            Target("external", "react"),
        ),
        (
            fact(
                "@tanstack/react-query",
                resolved="node_modules/.pnpm/@tanstack+react-query@5.90.2/node_modules/"
                "@tanstack/react-query/build/modern/index.js",
            ),
            Target("external", "@tanstack/react-query"),
        ),
        (fact("@acme/ui", resolved="../ui/src/index.ts"), Target("external", "@acme/ui")),
        (fact("../../shared/x", resolved="../shared/x.ts"), Target("external", "../shared")),
        (fact("../..", resolved="../.."), Target("external", "../..")),
        (
            fact("~/vendor/lib", resolved="node_modules/some-lib/index.js", alias=False),
            Target("external", "some-lib"),
        ),
    ],
)
def test_classifies_every_kind_of_specifier(given, expected):
    assert classify(given) == expected


def test_imports_carry_flags_and_externals_come_after_the_internal_nodes():
    m = build_model(
        facts(
            (
                "a.ts",
                [
                    fact("./b", resolved="b.ts", line=2, type_only=True),
                    fact("react", line=3),
                    fact("./c", resolved="c.ts", line=4, lazy=True),
                ],
            ),
            ("b.ts", []),
            ("c.ts", []),
        ),
        "p",
    )

    assert [
        (i.importer, i.imported, i.file, i.line, i.type_checking, i.lazy) for i in m.imports
    ] == [
        ("p/a.ts", "p/b.ts", "a.ts", 2, True, False),
        ("p/a.ts", "p/c.ts", "a.ts", 4, False, True),
        ("p/a.ts", "react", "a.ts", 3, False, False),
    ]
    assert (m.nodes[-1].id, m.nodes[-1].parent, m.nodes[-1].kind) == ("react", None, "external")


def test_a_resolved_internal_file_outside_the_file_list_becomes_a_module():
    m = build_model(facts(("a.ts", [fact("./legacy.js", resolved="legacy.js")])), "p")

    assert ("p/legacy.js", "module", "legacy.js") in {(n.id, n.kind, n.file) for n in m.nodes}
    assert [(i.importer, i.imported) for i in m.imports] == [("p/a.ts", "p/legacy.js")]


def test_dynamic_and_unresolved_imports_become_warnings():
    m = build_model(
        facts(
            (
                "a.ts",
                [
                    fact(None, line=5, dynamic=True, text="return import(name);"),
                    fact("./missing", line=2),
                ],
            )
        ),
        "p",
    )

    assert [(w.kind, w.module, w.file, w.line, w.target) for w in m.warnings] == [
        ("unresolved_import", "p/a.ts", "a.ts", 2, "./missing"),
        ("dynamic_import", "p/a.ts", "a.ts", 5, None),
    ]
    assert m.imports == ()


def test_the_definition_counts_come_from_the_facts():
    m = build_model(facts(("types.ts", [], (1, 1)), ("order.ts", [], (1, 4))), "p")

    assert {n.id: (n.abstractions, n.definitions) for n in m.nodes if n.file} == {
        "p/order.ts": (1, 4),
        "p/types.ts": (1, 1),
    }


@pytest.fixture
def widget(tmp_path, monkeypatch):
    """A TypeScript project in the folder `widget`, its compiler's answer made up."""
    monkeypatch.setattr(typescript, "read_facts", lambda repo, tsconfig: facts(("a.ts", [])))
    repo = tmp_path / "widget"
    repo.mkdir()
    (repo / "tsconfig.json").write_text("{}")
    return repo


def test_a_project_is_known_by_its_npm_name_with_and_without_the_scope(widget):
    (widget / "package.json").write_text(json.dumps({"name": "@acme/core"}))

    found = read_typescript(Source(widget))
    assert found.model.project == "core"
    assert found.known_as == {"@acme/core", "core"}

    asked = read_typescript(Source(widget, package="mine"))
    assert (asked.model.project, asked.known_as) == ("mine", {"@acme/core", "core"})


@pytest.mark.parametrize("text", [None, "{not valid json", "[]", '{"name": ""}'])
def test_a_project_with_no_npm_name_is_named_after_its_folder(widget, text):
    if text is not None:
        (widget / "package.json").write_text(text)

    found = read_typescript(Source(widget))
    assert (found.model.project, found.known_as) == ("widget", frozenset())


def test_a_typescript_project_has_one_source_root(widget):
    with pytest.raises(ExtractionError, match="has one source root; source_roots lists 2"):
        read_typescript(Source(widget, source_roots=("src", "lib")))
