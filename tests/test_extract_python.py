"""The Python extractor: grimp's import graph turned into the model (A1-A3, A6)."""

from pathlib import Path

import pytest

from archview.extract.python import build_model

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def sample():
    return build_model("sample", FIXTURES)


def test_builds_a_node_for_every_package_and_module_in_the_tree(sample):
    assert [(n.id, n.kind) for n in sample.nodes] == [
        ("sample", "package"),
        ("sample.api", "package"),
        ("sample.api.routes", "module"),
        ("sample.domain", "package"),
        ("sample.domain.model", "module"),
        ("sample.domain.ports", "module"),
        ("sample.infra", "package"),
        ("sample.infra.cache", "module"),
        ("sample.infra.db", "module"),
        ("sample.services", "package"),
        ("sample.services.pricing", "module"),
        ("grimp", "external"),
    ]


def test_records_the_source_file_of_packages_and_modules(sample):
    files = {n.id: n.file for n in sample.nodes}
    assert files["sample.api"] == "sample/api/__init__.py"
    assert files["sample.api.routes"] == "sample/api/routes.py"


def test_resolves_from_package_import_module_to_that_module(sample):
    assert ("sample.services.pricing", "sample.domain.model") in {
        (i.importer, i.imported) for i in sample.imports
    }


def test_resolves_from_package_import_attribute_to_the_package(sample):
    assert ("sample.api.routes", "sample.domain") in {
        (i.importer, i.imported) for i in sample.imports
    }


def test_records_the_file_and_line_behind_each_import(sample):
    imp = next(
        i
        for i in sample.imports
        if (i.importer, i.imported) == ("sample.api.routes", "sample.services.pricing")
    )
    assert (imp.file, imp.line, imp.text) == (
        "sample/api/routes.py",
        11,
        "from sample.services import pricing",
    )


def test_captures_imports_written_inside_a_function(sample):
    assert ("sample.services.pricing", "sample.infra.cache") in {
        (i.importer, i.imported) for i in sample.imports
    }


def test_ignores_stdlib_and_squashes_third_party_packages_into_external_nodes(sample):
    outside = {i.imported for i in sample.imports if not i.imported.startswith("sample")}
    externals = [(n.id, n.parent, n.file) for n in sample.nodes if n.kind == "external"]

    assert outside == {"grimp"}
    assert externals == [("grimp", None, None)]


def test_flags_type_checking_and_lazy_imports(sample):
    flags = {(i.importer, i.imported): (i.type_checking, i.lazy) for i in sample.imports}

    assert flags[("sample.api.routes", "sample.infra.db")] == (True, False)
    assert flags[("sample.services.pricing", "sample.infra.cache")] == (False, True)
    assert flags[("sample.api.routes", "sample.services.pricing")] == (False, False)


def test_marks_modules_that_define_abstractions(sample):
    assert [n.id for n in sample.nodes if n.abstract] == ["sample.domain.ports"]


def test_reports_dynamic_imports_as_warnings(sample):
    assert [(w.kind, w.file, w.line, w.target) for w in sample.warnings] == [
        ("dynamic_import", "sample/infra/cache.py", 11, "sample.api.routes")
    ]


def test_does_not_leave_the_analysed_project_on_the_import_path(sample):
    import sys

    assert str(FIXTURES) not in sys.path


def test_data_and_errors_are_known_through_the_files_they_inherit_from(tmp_path):
    """Including a package that only passes a name on, by name or by star (ADR 0048)."""
    sources = {
        "__init__.py": "",
        "errors.py": "class ShopProblem(Exception): ...\nclass Late(ShopProblem): ...\n",
        "models/__init__.py": "from .base import *\nfrom .money import Money as Price\n",
        "models/base.py": "from pydantic import BaseModel\nclass Out(BaseModel): ...\n",
        "models/money.py": "class Money:\n    def add(self): ...\n",
        "a.py": "from shop.models import Out, Price\nclass A(Out): ...\nclass B(Price): ...\n",
        "b.py": "import shop.models.base\nclass C(shop.models.base.Out): ...\n",
        "c.py": "from shop import errors as e\nclass Lost(e.ShopProblem): ...\n",
        "d.py": "from shop.a import A\nclass D(A):\n    def total(self): ...\n",
    }
    for file, source in sources.items():
        path = tmp_path / "shop" / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source)

    counted = {n.id: n.definitions for n in build_model("shop", tmp_path).nodes if n.definitions}

    # B, whose base does something; D, which does something itself; and Money.
    assert counted == {"shop.a": 1, "shop.d": 1, "shop.models.money": 1}


def test_counts_the_public_definitions_of_each_module(tmp_path):
    files = {
        "app/__init__.py": "",
        "app/reexports/__init__.py": "from app.reexports.a import A\n\n__all__ = ['A']\n",
        "app/reexports/a.py": "class A: ...\ndef make(): ...\n",
        "app/ports.py": "from typing import Protocol\nclass Port(Protocol): ...\nclass Row: ...\n",
        "app/settings.py": "DEBUG = True\n",
    }
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text)

    nodes = build_model("app", tmp_path).nodes

    assert {n.id: (n.abstractions, n.definitions) for n in nodes} == {
        "app": (0, 0),
        "app.ports": (1, 2),
        "app.reexports": (0, 0),
        "app.reexports.a": (0, 2),
        "app.settings": (0, 0),
    }


# ---------- a package named like a standard library module ----------


@pytest.fixture
def statistics(tmp_path):
    """Its own modules and the imports between them, beside real standard library ones."""
    files = {
        "__init__.py": "MEAN = 1\n",
        "a.py": "import json\nimport statistics\nfrom statistics import b\nimport os.path\n",
        "b.py": (
            "import importlib\n"
            'importlib.import_module("statistics.a")\n'
            'importlib.import_module("json.decoder")\n'
        ),
    }
    (tmp_path / "statistics").mkdir()
    for name, text in files.items():
        (tmp_path / "statistics" / name).write_text(text)
    return build_model("statistics", tmp_path)


def test_a_package_named_like_a_standard_module_keeps_its_own_modules(statistics):
    assert [(n.id, n.parent, n.kind) for n in statistics.nodes] == [
        ("statistics", None, "package"),
        ("statistics.a", "statistics", "module"),
        ("statistics.b", "statistics", "module"),
    ]


def test_an_import_of_the_package_itself_is_not_taken_for_the_standard_module(statistics):
    assert [(i.importer, i.imported, i.line) for i in statistics.imports] == [
        ("statistics.a", "statistics", 2),
        ("statistics.a", "statistics.b", 3),
    ]


def test_a_dynamic_import_of_its_own_module_is_still_a_warning(statistics):
    assert [(w.module, w.target) for w in statistics.warnings] == [("statistics.b", "statistics.a")]


def test_an_extra_root_named_like_a_standard_module_is_part_of_the_project(tmp_path):
    for name, text in {"app/a.py": "import json\nimport profile\n", "profile/b.py": ""}.items():
        (tmp_path / name).parent.mkdir()
        (tmp_path / name).parent.joinpath("__init__.py").touch()
        (tmp_path / name).write_text(text)

    model = build_model("app", tmp_path, extra=(("profile", tmp_path),))

    assert [n.id for n in model.nodes] == ["app", "app.a", "profile", "profile.b"]
    assert [(i.importer, i.imported) for i in model.imports] == [("app.a", "profile")]
