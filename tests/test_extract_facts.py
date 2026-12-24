"""The ast pass: import context, abstractness and dynamic imports (A4, A5, A9; ADR 0002)."""

from textwrap import dedent

from archview.extract.facts import scan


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
    """How many public definitions are abstract, and how many there are."""
    f = facts(source)
    return f.abstractions, f.definitions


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

    assert (f.definitions, f.abstractions, f.dynamic, f.flags(1)) == (0, 0, (), set())


def test_a_very_long_expression_is_read():
    """Generated code adds hundreds of strings in one line, nested as deep as it is long."""
    source = "x = " + " + ".join(["'a'"] * 5000) + "\ndef f():\n    import os\n"

    assert scan(source).flags(3) == {"lazy"}
