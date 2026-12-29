"""The Node half: what `typescript.mjs` reports for the fixture project (ADR 0010)."""

import json
import subprocess

import pytest

from archview.extract import typescript
from archview.extract.typescript import ExtractionError, build_model, read_facts
from tests.typescript_support import TS_SAMPLE, requires_node, requires_typescript


@pytest.fixture(scope="module")
def facts():
    if not (TS_SAMPLE / "node_modules" / "typescript").is_dir():
        pytest.skip("run npm ci --prefix tests/fixtures/ts-sample")
    return read_facts(TS_SAMPLE, TS_SAMPLE / "tsconfig.json")


def imports_of(facts, file):
    return {
        i["specifier"]: i for i in next(f for f in facts["files"] if f["file"] == file)["imports"]
    }


@requires_typescript
def test_lists_the_files_of_every_referenced_project_sorted(facts):
    files = [f["file"] for f in facts["files"]]

    assert files == sorted(files)
    assert set(files) == {
        "app/index.tsx",
        "app/screens/Home.tsx",
        "app/screens/Home.web.tsx",
        "components/Button.tsx",
        "components/Transitions/Transitions.tsx",
        "components/Transitions/Transitions/Fade.tsx",
        "components/index.ts",
        "domain/Repository.ts",
        "domain/order.ts",
        "domain/types.ts",
        "services/__mocks__/pricing.ts",
        "services/pricing.test.ts",
        "services/pricing.ts",
        "utils/format.ts",
        "vite.config.ts",
    }


@requires_typescript
def test_resolves_paths_aliases_barrels_and_same_named_directories(facts):
    assert (
        imports_of(facts, "domain/order.ts")["@/services/pricing"]["resolved"]
        == "services/pricing.ts"
    )
    assert imports_of(facts, "app/index.tsx")["@/components"]["resolved"] == "components/index.ts"
    assert (
        imports_of(facts, "components/Transitions/Transitions.tsx")["./Transitions/Fade"][
            "resolved"
        ]
        == "components/Transitions/Transitions/Fade.tsx"
    )
    assert (
        imports_of(facts, "app/screens/Home.web.tsx")["./Home"]["resolved"]
        == "app/screens/Home.tsx"
    )


@requires_typescript
def test_flags_type_only_lazy_and_dynamic_imports(facts):
    home = imports_of(facts, "app/screens/Home.tsx")
    app = imports_of(facts, "app/index.tsx")
    button = imports_of(facts, "components/Button.tsx")

    assert (home["@/domain/types"]["type_only"], home["@/domain/order"]["type_only"]) == (
        True,
        False,
    )
    assert (app["@/app/screens/Home"]["lazy"], app["@/app/screens/Home"]["resolved"]) == (
        True,
        "app/screens/Home.tsx",
    )
    assert app[None]["dynamic"] is True
    assert (button["../utils/legacy.js"]["lazy"], button["../utils/legacy.js"]["resolved"]) == (
        True,
        "utils/legacy.js",
    )
    assert button["@tanstack/react-query"]["lazy"] is False


@requires_typescript
def test_marks_builtins_and_unresolved_aliases(facts):
    fmt = imports_of(facts, "utils/format.ts")
    button = imports_of(facts, "components/Button.tsx")

    assert (fmt["fs"]["builtin"], fmt["node:path"]["builtin"]) == (True, True)
    assert (fmt["@/utils/missing"]["resolved"], fmt["@/utils/missing"]["alias"]) == (None, True)
    assert (button["@/assets/icon.png"]["resolved"], button["@/assets/icon.png"]["alias"]) == (
        None,
        True,
    )
    assert (
        button["@tanstack/react-query"]["resolved"],
        button["@tanstack/react-query"]["alias"],
    ) == (
        None,
        False,
    )


@requires_typescript
def test_records_the_line_and_its_text(facts):
    order = imports_of(facts, "domain/order.ts")["@/services/pricing"]

    assert (order["line"], order["text"]) == (2, 'import { discount } from "@/services/pricing";')


@requires_typescript
def test_a_wrapped_import_is_recorded_whole_not_by_its_first_line(facts):
    button = imports_of(facts, "components/Button.tsx")["@tanstack/react-query"]

    assert (button["line"], button["text"]) == (
        1,
        'import { useMutation, useQuery, } from "@tanstack/react-query";',
    )


@pytest.fixture
def read(tmp_path):
    """The facts of one file, `a.ts`, in a project with a `lib/` and some path aliases."""
    (tmp_path / "node_modules").symlink_to(TS_SAMPLE / "node_modules")
    paths = {
        "lib": ["./lib/index.ts"],
        "icons": ["./icons.gen"],
        "@/*": ["./gone/*"],
        "up/*": ["../*"],
    }
    options = {"baseUrl": ".", "ignoreDeprecations": "6.0", "paths": paths}
    (tmp_path / "tsconfig.json").write_text(
        json.dumps({"compilerOptions": options, "include": ["a.ts"]})
    )
    (tmp_path / "lib").mkdir()
    (tmp_path / "lib" / "index.ts").write_text("export const x = 1;\n")

    def read(text):
        (tmp_path / "a.ts").write_text(text)
        return read_facts(tmp_path, tmp_path / "tsconfig.json")["files"][0]

    return read


def kinds(found):
    return [
        (i["specifier"], i["resolved"], i["type_only"], i["lazy"], i["dynamic"])
        for i in found["imports"]
    ]


@requires_typescript
def test_reads_import_equals_and_re_exports(read):
    found = read(
        'import a = require("./lib");\n'
        'import type b = require("./lib");\n'
        "import c = require(name);\n"
        "import d = Some.Name;\n"
        'export { x } from "./lib";\n'
        'export type { y } from "./lib";\n'
        'export * from "./lib";\n'
        "const n = 1;\nexport { n };\n"
    )

    assert kinds(found) == [
        ("./lib", "lib/index.ts", False, False, False),
        ("./lib", "lib/index.ts", True, False, False),
        (None, None, False, False, True),
        ("./lib", "lib/index.ts", False, False, False),
        ("./lib", "lib/index.ts", True, False, False),
        ("./lib", "lib/index.ts", False, False, False),
    ]


@requires_typescript
def test_calls_are_lazy_when_they_run_later(read):
    found = read(
        'require("./lib");\nimport("./lib");\nimport(`./lib`);\nrequire();\n'
        'function f() { return require("./lib"); }\n'
        "const g = () => { class C { m() { require(name); } } };\n"
    )

    assert kinds(found) == [
        ("./lib", "lib/index.ts", False, False, False),
        ("./lib", "lib/index.ts", False, True, False),
        ("./lib", "lib/index.ts", False, True, False),
        (None, None, False, False, True),
        ("./lib", "lib/index.ts", False, True, False),
        (None, None, False, True, True),
    ]


@requires_typescript
@pytest.mark.parametrize(
    ("text", "counts"),
    [
        ("export interface A { f(): void }\n", (1, 1)),
        ("export abstract class A {}\n", (1, 1)),
        ("export class A {}\nexport function f() {}\n", (0, 2)),
        ("export interface A { f(): void }\nexport class B implements A {}\n", (1, 2)),
        ("export const f = () => 1;\nexport const g = function () {};\n", (0, 2)),
        ("export default function () {}\n", (0, 1)),
        ("export default () => 1;\n", (0, 1)),
        ("export default abstract class {}\n", (1, 1)),
        # named or default exports of something declared above count like `export` on it
        ("interface A { f(): 1 }\nclass B {}\nexport type { A };\nexport { B as C };\n", (1, 2)),
        ("const f = () => 1;\nexport default f;\n", (0, 1)),
        ("function f() {}\nexport { f };\nexport default f;\n", (0, 1)),
        # overloads are one function; a class and an interface of one name are one, concrete
        ("export function f(x: 1): 1;\nexport function f(x: any) { return x; }\n", (0, 1)),
        ("export interface A { f(): 1 }\nexport class A {}\n", (0, 1)),
        ("export interface A { f(): 1 }\nexport const A = 1;\n", (1, 1)),
        # not exported, nested, a constant, a type alias or a re-export
        ("interface A {}\nclass B {}\nfunction f() {}\n", (0, 0)),
        ("export function f() { abstract class A {} }\n", (0, 1)),
        ("namespace N { export abstract class A {} }\n", (0, 0)),
        ("export const b = 1;\nexport default 1;\n", (0, 0)),
        ("export type A = { b: 1 };\n", (0, 0)),
        ('export { A } from "./lib";\nexport * from "./lib";\n', (0, 0)),
        ('import { A } from "./lib";\nexport { A };\n', (0, 0)),
        ("", (0, 0)),
        # an enum, and an interface with no function in it, only hold values (ADR 0048)
        ("export enum E { X }\n", (0, 0)),
        ("export interface A {}\n", (0, 0)),
        ("export interface A { a: string; b?: number[]; [key: string]: unknown }\n", (0, 0)),
        # a function in it, however it is written, is something to implement
        ("export interface A { f: () => void }\n", (1, 1)),
        ("export interface A { a: string; f?: ((x: 1) => void) | null }\n", (1, 1)),
        ("export interface A { on: { change(): void } }\n", (1, 1)),
        ("export interface A { (x: 1): 2 }\n", (1, 1)),
        ("export interface A { new (x: 1): Date }\n", (1, 1)),
        # what an interface extends may hold one; unknown, it is given the benefit of the doubt
        ("interface B { f(): 1 }\nexport interface A extends B { a: 1 }\n", (1, 1)),
        ("interface B { b: 1 }\nexport interface A extends B { a: 1 }\n", (0, 0)),
        ('import { B } from "react";\nexport interface A extends B {}\n', (1, 1)),
        # errors, whatever they can do
        ("export class A extends Error { hint() {} }\n", (0, 0)),
        ("class B extends TypeError {}\nexport class A extends B {}\n", (0, 0)),
        ("export class A extends axios.AxiosError {}\n", (0, 0)),
        ("export const A = class extends Error {};\n", (0, 0)),
        # a class is a class, also with nothing but fields
        ("export class A { a = 1; }\nexport class B extends Unknown {}\n", (0, 2)),
    ],
)
def test_counts_the_exported_definitions_of_a_file(read, text, counts):
    assert counted({"files": [read(text)]})["app/a.ts"] == counts


def counted(facts):
    """For each file, how many of its definitions are abstract, and how many count."""
    nodes = build_model(facts, "app", "").nodes
    return {n.id: (n.abstractions, n.definitions) for n in nodes if n.file}


@requires_typescript
def test_a_base_is_followed_to_the_file_that_defines_it(tmp_path):
    """Through a barrel, a rename, a namespace and a default import (ADR 0048)."""
    (tmp_path / "node_modules").symlink_to(TS_SAMPLE / "node_modules")
    (tmp_path / "tsconfig.json").write_text(json.dumps({"include": ["*.ts"]}))
    sources = {
        "base.ts": "export interface Row { id: string }\nexport interface Port { f(): 1 }\n",
        "problem.ts": "export default class Problem extends Error {}\n",
        "barrel.ts": 'export * from "./base";\nexport { Port as Socket } from "./base";\n',
        "a.ts": 'import { Row } from "./barrel";\nexport interface A extends Row {}\n',
        "b.ts": 'import type { Socket as S } from "./barrel";\nexport interface B extends S {}\n',
        "c.ts": 'import * as all from "./barrel";\nexport interface C extends all.Row {}\n',
        "d.ts": 'import Problem from "./problem";\nexport class D extends Problem {}\n',
    }
    for file, source in sources.items():
        (tmp_path / file).write_text(source)

    assert counted(read_facts(tmp_path, tmp_path / "tsconfig.json")) == {
        "app/a.ts": (0, 0),
        "app/b.ts": (1, 1),
        "app/barrel.ts": (0, 0),
        "app/base.ts": (1, 1),
        "app/c.ts": (0, 0),
        "app/d.ts": (0, 0),
        "app/problem.ts": (0, 0),
    }


@requires_typescript
def test_an_unresolved_import_is_an_alias_when_the_tsconfig_leads_it_into_the_repo(read):
    names = ["lib", "icons", "@/b", "up/b", "@", "left-pad"]

    found = read("".join(f'import "{name}";\n' for name in names))

    assert [(i["specifier"], i["resolved"], i["alias"]) for i in found["imports"]] == [
        ("lib", "lib/index.ts", False),
        ("icons", None, True),
        ("@/b", None, True),
        ("up/b", None, False),
        ("@", None, False),
        ("left-pad", None, False),
    ]


@requires_typescript
def test_a_pathological_statement_is_truncated(tmp_path):
    (tmp_path / "node_modules").symlink_to(TS_SAMPLE / "node_modules")
    (tmp_path / "tsconfig.json").write_text(json.dumps({"include": ["*.ts"]}))
    names = ",\n".join(f"  name{i} as renamed{i}" for i in range(40))
    (tmp_path / "a.ts").write_text(f"import {{\n{names},\n}} from './b';\n")

    text = read_facts(tmp_path, tmp_path / "tsconfig.json")["files"][0]["imports"][0]["text"]

    assert len(text) == 200
    assert text.startswith("import { name0 as renamed0, name1 as renamed1,")
    assert text.endswith("…")


@requires_typescript
def test_a_referenced_sibling_package_outside_the_repo_is_not_a_file_of_this_one(tmp_path):
    (tmp_path / "core" / "src").mkdir(parents=True)
    (tmp_path / "core" / "src" / "x.ts").write_text("export const x = 1;\n")
    (tmp_path / "core" / "tsconfig.json").write_text(
        json.dumps({"compilerOptions": {"composite": True}, "include": ["src"]})
    )
    app = tmp_path / "app"
    (app / "src").mkdir(parents=True)
    (app / "node_modules").symlink_to(TS_SAMPLE / "node_modules")
    (app / "src" / "a.ts").write_text(
        'import { x } from "../../core/src/x";\nexport const a = x;\n'
    )
    (app / "tsconfig.json").write_text(
        json.dumps(
            {
                "compilerOptions": {"composite": True},
                "include": ["src"],
                "references": [{"path": "../core"}],
            }
        )
    )

    facts = read_facts(app, app / "tsconfig.json")

    assert [f["file"] for f in facts["files"]] == ["src/a.ts"]
    assert facts["files"][0]["imports"][0]["resolved"] == "../core/src/x.ts"


@requires_typescript
def test_counts_the_definitions_of_every_file_in_the_project(facts):
    counts = counted(facts)

    assert counts["app/domain/types.ts"] == (0, 0)  # an interface with two values in it
    assert counts["app/domain/Repository.ts"] == (1, 1)
    assert counts["app/domain/order.ts"] == (0, 1)


@requires_node
def test_a_repo_without_typescript_installed_says_to_run_npm_install(tmp_path):
    (tmp_path / "tsconfig.json").write_text(json.dumps({"include": ["*.ts"]}))
    (tmp_path / "a.ts").write_text("export const a = 1;\n")

    with pytest.raises(ExtractionError, match=r"typescript not found in .*; run npm install"):
        read_facts(tmp_path, tmp_path / "tsconfig.json")


@requires_node
def test_a_missing_repo_is_one_line_not_a_stack_trace(tmp_path):
    missing = tmp_path / "gone"

    with pytest.raises(ExtractionError, match="no such directory") as error:
        read_facts(missing, missing / "tsconfig.json")

    assert "\n" not in str(error.value)


@requires_typescript
def test_a_broken_extends_is_an_error_not_a_quiet_fallback(tmp_path):
    (tmp_path / "node_modules").symlink_to(TS_SAMPLE / "node_modules")
    (tmp_path / "tsconfig.json").write_text(json.dumps({"extends": "./missing.json"}))
    (tmp_path / "a.ts").write_text("export const a = 1;\n")

    with pytest.raises(ExtractionError, match=r"tsconfig\.json: .*missing\.json"):
        read_facts(tmp_path, tmp_path / "tsconfig.json")


def test_no_node_on_the_path_is_an_error(monkeypatch, tmp_path):
    monkeypatch.setattr(typescript.shutil, "which", lambda _: None)

    with pytest.raises(ExtractionError, match="node not found on PATH"):
        read_facts(tmp_path, tmp_path / "tsconfig.json")


def test_a_wedged_node_run_times_out_instead_of_hanging(monkeypatch, tmp_path):
    monkeypatch.setattr(typescript.shutil, "which", lambda _: "/usr/bin/node")

    def hang(*args, **kwargs):
        assert kwargs["timeout"] == typescript.TIMEOUT
        raise subprocess.TimeoutExpired(args[0], kwargs["timeout"])

    monkeypatch.setattr(typescript.subprocess, "run", hang)

    with pytest.raises(ExtractionError, match=r"did not finish within 120s"):
        read_facts(tmp_path, tmp_path / "tsconfig.json")
