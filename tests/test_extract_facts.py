"""The ast pass: import context, abstractness and dynamic imports (A4, A5, A9; ADR 0002)."""

from textwrap import dedent

import pytest

from archkeep.extract.definitions import Names, count
from archkeep.extract.facts import KNOWN, scan


def facts(source: str):
    return scan(dedent(source))


def test_flags_imports_under_type_checking():
    f = facts("""
        from typing import TYPE_CHECKING
        import typing
        if TYPE_CHECKING:
            from a import b
        if typing.TYPE_CHECKING:
            import c
        else:
            import d
    """)

    assert f.flags(5) == {"type_checking"}
    assert f.flags(7) == {"type_checking"}
    assert f.flags(9) == set()


def test_flags_imports_inside_functions_as_lazy_but_not_class_bodies():
    f = facts("""
        def load():
            import a
        async def fetch():
            from b import c
        class K:
            import d
            def m(self):
                if True:
                    import e
    """)

    assert f.flags(3) == {"lazy"}
    assert f.flags(5) == {"lazy"}
    assert f.flags(7) == set()
    assert f.flags(10) == {"lazy"}


def test_a_multi_line_import_is_found_by_its_first_line():
    f = facts("""
        def load():
            from a import (
                b,
                c,
            )
    """)

    assert f.flags(3) == {"lazy"}


def counts(source: str) -> tuple[int, int]:
    """How many of a file's definitions are abstract, and how many count."""
    found = count({"m": facts(source).names}, [], KNOWN)["m"]
    return found.abstractions, found.definitions


def test_a_protocol_or_an_abc_is_an_abstract_definition():
    for source in (
        "from typing import Protocol\nclass Port(Protocol):\n    def get(self): ...\n",
        "import typing\nclass Port(typing.Protocol[T]):\n    pass\n",
        "from abc import ABC\nclass Base(ABC):\n    pass\n",
        "import abc\nclass Base(metaclass=abc.ABCMeta):\n    pass\n",
        "from abc import abstractmethod\nclass Base:\n    @abstractmethod\n    def run(s): ...\n",
    ):
        assert counts(source) == (1, 1), source


def test_classes_and_functions_count_next_to_the_interface_they_share_a_file_with():
    assert counts("""
        from typing import Protocol
        class Port(Protocol):
            def get(self): ...
        class Adapter(Port):
            def get(self): ...
        def make(): ...
        async def fetch(): ...
    """) == (1, 4)


def test_private_names_do_not_count():
    assert counts("""
        from typing import Protocol
        class _Port(Protocol): ...
        class Order: ...
        def _helper(): ...
        def __getattr__(name): ...
    """) == (0, 1)


def test_methods_and_nested_definitions_do_not_count():
    assert counts("""
        from abc import ABC
        class Order:
            class Line(ABC): ...
            def total(self): ...
        def price():
            class Local(ABC): ...
            def inner(): ...
    """) == (0, 2)


def test_constants_and_reexports_do_not_count():
    for source in (
        "",
        '"""Only a docstring."""\n',
        "FRONT = 'front'\nTIMEOUT: int = 3\n",
        "from a.b import C\n\n__all__ = ['C']\n",
        "try:\n    from a import b\nexcept ImportError:\n    b = None\n",
    ):
        assert counts(source) == (0, 0), source


def test_a_definition_under_a_condition_counts_and_its_alternatives_count_once():
    assert counts("""
        import sys
        if sys.version_info > (3, 13):
            def load(): ...
        elif sys.platform == "win32":
            def load(): ...
        else:
            def load(): ...
        try:
            import x
        except ImportError:
            class X: ...
        with quiet():
            def shown(): ...
    """) == (0, 3)


def test_overloads_are_one_function():
    assert counts("""
        from typing import overload
        @overload
        def get(x: int) -> int: ...
        @overload
        def get(x: str) -> str: ...
        def get(x): return x
    """) == (0, 1)


def test_a_name_is_abstract_only_when_all_its_definitions_are():
    assert counts("""
        from typing import TYPE_CHECKING, Protocol
        if TYPE_CHECKING:
            class Port(Protocol): ...
        else:
            class Port: ...
    """) == (0, 1)


def test_an_exception_next_to_an_interface_does_not_make_it_concrete():
    """The shop's gateway.py."""
    assert counts("""
        from typing import Protocol
        class PaymentDeclined(Exception):
            def __init__(self, card): ...
            def advice(self): ...
        class CardExpired(PaymentDeclined): ...
        class Stopped(KeyboardInterrupt): ...
        class NotFound(web.HTTPError): ...
        class PaymentGateway(Protocol):
            def charge(self): ...
    """) == (1, 1)


@pytest.mark.parametrize(
    "written",
    [
        "@dataclass\nclass X:\n    a: int\n",
        "@dataclasses.dataclass(frozen=True)\nclass X(Generic[T]):\n    a: T\n",
        "@define\nclass X:\n    a: int\n",
        "class X(BaseModel):\n    a: int\n",
        "class X(pydantic.BaseModel):\n    a: int\n",
        "from pydantic import BaseModel as Model\nclass X(Model):\n    a: int\n",
        "class X(NamedTuple):\n    a: int\n",
        "class X(TypedDict, total=False):\n    a: int\n",
        "class X(StrEnum):\n    A = 'a'\n",
        "class X(str, enum.Enum):\n    A = 'a'\n",
    ],
)
def test_data_does_not_count(written):
    assert counts(written) == (0, 0)


def test_data_with_a_public_method_or_property_counts():
    for method in (
        "def total(self): ...",
        "async def load(self): ...",
        "@property\n    def total(self): ...",
        "@classmethod\n    def of(cls): ...",
    ):
        assert counts(f"@dataclass\nclass X:\n    a: int\n    {method}\n") == (0, 1), method


def test_a_validator_or_a_private_method_leaves_data_data():
    for method in (
        "def _round(self): ...",
        "def __post_init__(self): ...",
        "@field_validator('a')\n    def check(cls, v): ...",
        "@pydantic.model_validator(mode='after')\n    def check(self): ...",
        "@field_serializer('a')\n    def show(self, v): ...",
    ):
        assert counts(f"class X(BaseModel):\n    a: int\n    {method}\n") == (0, 0), method


def test_a_plain_class_counts_even_with_nothing_in_it():
    assert counts("class X:\n    a = 1\nclass Y(Unknown): ...\n") == (0, 2)


def test_a_dataclass_that_implements_an_interface_counts():
    assert counts("""
        class Port(Protocol):
            def get(self): ...
        @dataclass
        class Adapter(Port):
            url: str
    """) == (1, 2)


def test_an_interface_that_only_holds_values_is_still_an_interface():
    assert counts("class Named(Protocol):\n    name: str\n") == (1, 1)
    assert counts("@dataclass\nclass Shape(ABC):\n    name: str\n") == (1, 1)


def test_notes_where_each_imported_name_comes_from():
    names = facts("""
        import a.b
        import a.c as c
        from d import E, F as G
        try:
            from fast import H
        except ImportError:
            from slow import H
        from i import *
        def load():
            from later import J
    """).names

    assert names.imported == {
        "a": (("a.b", 2),),
        "c": (("a.c", 3),),
        "E": (("E", 4),),
        "G": (("F", 4),),
        "H": (("H", 6), ("H", 8)),
        "*": (("*", 9),),
    }


def test_reports_dynamic_imports_with_their_literal_target():
    f = facts("""
        import importlib
        from importlib import import_module
        def load(name):
            importlib.import_module("pkg.plugins.x")
            import_module(name)
            return __import__("os")
    """)

    assert [(d.line, d.target) for d in f.dynamic] == [
        (5, "pkg.plugins.x"),
        (6, None),
        (7, "os"),
    ]
    assert f.dynamic[0].text == 'importlib.import_module("pkg.plugins.x")'


def test_unparseable_source_yields_no_facts():
    f = scan("def broken(:\n")

    assert (f.names, f.dynamic, f.flags(1)) == (Names(), (), set())


def test_a_very_long_expression_is_read():
    """Generated code adds hundreds of strings in one line, nested as deep as it is long."""
    source = "x = " + " + ".join(["'a'"] * 5000) + "\ndef f():\n    import os\n"

    assert scan(source).flags(3) == {"lazy"}
