"""Hierarchy on node ids, for '.' (Python) and '/' (TypeScript) alike."""

import pytest

from archview.model.graph import Model, Node
from archview.model.names import (
    ancestors,
    last,
    meeting_point,
    parent,
    stripped_source_root,
    truncate,
    within,
)
from tests.builders import model


@pytest.mark.parametrize(
    ("name", "ancestor", "sep", "expected"),
    [
        ("app.api.routes", "app.api", ".", True),
        ("app.api", "app.api", ".", True),
        ("app.apis", "app.api", ".", False),
        ("app/components/Button.tsx", "app/components", "/", True),
        ("app/components.tsx", "app/components", "/", False),
        ("app/ui/Button.web.tsx", "app/ui/Button", "/", False),
    ],
)
def test_within_needs_the_separator_after_the_ancestor(name, ancestor, sep, expected):
    assert within(name, ancestor, sep) is expected


def test_parent_ancestors_last_and_truncate_split_on_the_given_separator():
    assert parent("app/ui/Button.web.tsx", "/") == "app/ui"
    assert parent("app", "/") is None
    assert ancestors("app/ui/Button.web.tsx", "/") == ["app", "app/ui", "app/ui/Button.web.tsx"]
    assert ancestors("app.api.routes", ".") == ["app", "app.api", "app.api.routes"]
    assert last("app/ui/Button.web.tsx", "/") == "Button.web.tsx"
    assert last("app.api.routes", ".") == "routes"
    assert truncate("app/ui/Button.tsx", 2, "/") == "app/ui"


@pytest.mark.parametrize(
    ("one", "other", "sep", "expected"),
    [
        ("a.b.c", "a.b.d.e", ".", "a.b"),
        ("a.b", "a.b.c", ".", "a.b"),
        ("a.b", "a.bc", ".", "a"),
        ("a.b", "x.b", ".", None),
        ("app/ui/Button.tsx", "app/ui/Button.web.tsx", "/", "app/ui"),
    ],
)
def test_two_names_meet_at_the_deepest_package_that_holds_both(one, other, sep, expected):
    assert meeting_point(one, other, sep) == expected
    assert meeting_point(other, one, sep) == expected


def test_stripped_source_root_is_the_directory_the_ids_lost():
    nodes = (
        Node("app", None, "package"),
        Node("app/x.ts", "app", "module", "src/x.ts"),
        Node("app/ui/y.ts", "app", "module", "src/ui/y.ts"),
    )
    m = Model("app", nodes, (), language="typescript", separator="/")

    assert stripped_source_root(m) == "src"


def test_stripped_source_root_is_empty_when_ids_start_at_the_repo():
    nodes = (Node("app", None, "package"), Node("app/x.ts", "app", "module", "x.ts"))
    m = Model("app", nodes, (), language="typescript", separator="/")

    assert stripped_source_root(m) == ""


def test_stripped_source_root_is_none_for_python():
    assert stripped_source_root(model(("app.x", "app.y"))) is None
