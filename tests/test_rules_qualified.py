"""Qualified names in one package's rules: `core.ports` names a part of `core` (#17)."""

from dataclasses import replace

import pytest

from archview.model.graph import Import, Node
from archview.rules.check import check
from archview.rules.config import Config, ConfigError, Forbidden
from archview.rules.scopes import check_scope
from tests.builders import model

PORTS = ("app.plugin.language", "app.core.ports.port")
TYPES = ("app.plugin.language", "app.core.types")
DESK = ("app.plugin.images", "app.core.desk.cast")
CONTRACT = {"plugin": ("core.ports", "core.types"), "core": ()}


def kinds(report):
    return [(p.kind, p.components, p.count) for p in report.problems]


def notices(report):
    return [w.message for w in report.warnings]


def test_a_qualified_grant_allows_imports_into_the_parts_it_names():
    report = check(model(PORTS, TYPES), Config(allowed=CONTRACT))

    assert report.problems == ()
    assert not [m for m in notices(report) if "has no modules" in m]


def test_a_qualified_grant_rejects_an_import_into_another_part_of_the_package():
    report = check(model(PORTS, TYPES, DESK), Config(allowed=CONTRACT))

    [problem] = report.problems
    assert (problem.kind, problem.components, problem.count) == (
        "not_allowed",
        ("plugin", "core.desk"),
        1,
    )
    assert problem.rule == "archview.allowed.plugin"
    assert [i.imported for i in problem.imports] == ["app.core.desk.cast"]
    assert "plugin may import only: core.ports, core.types" in problem.hint


def test_an_import_of_the_package_root_is_outside_a_qualified_grant():
    report = check(
        model(PORTS, TYPES, ("app.plugin.language", "app.core")), Config(allowed=CONTRACT)
    )

    assert kinds(report) == [("not_allowed", ("plugin", "core"), 1)]


def test_a_plain_grant_of_the_package_still_allows_every_part_of_it():
    allowed = {"plugin": ("core",), "core": ()}

    assert check(model(PORTS, TYPES, DESK), Config(allowed=allowed)).problems == ()


def test_a_qualified_grant_no_import_reaches_is_an_unused_allowance():
    report = check(
        model(PORTS, ("app.core.types", "app.core.ports.port")), Config(allowed=CONTRACT)
    )

    assert report.unused == (("plugin", "core.types"),)


def test_a_qualified_grant_reaches_its_whole_subtree():
    deep = ("app.plugin.language", "app.core.ports.sub.deep")
    allowed = {"plugin": ("core.ports",), "core": ()}

    assert check(model(deep), Config(allowed=allowed)).problems == ()


def test_a_qualified_forbidden_target_fires_on_that_subtree_and_nowhere_else():
    config = Config(
        allowed={"plugin": ("core",), "core": ()},
        forbidden=(Forbidden("plugin", "core.desk"),),
    )

    report = check(model(PORTS, TYPES, DESK), config)

    [problem] = report.problems
    assert (problem.kind, problem.components, problem.count) == (
        "forbidden",
        ("plugin", "core.desk"),
        1,
    )
    assert problem.rule == "archview.forbidden"
    assert [i.imported for i in problem.imports] == ["app.core.desk.cast"]


def test_a_qualified_forbidden_target_takes_the_wildcard_source():
    config = Config(allowed={"plugin": "all", "core": ()}, forbidden=(Forbidden("*", "core.desk"),))

    assert kinds(check(model(PORTS, DESK), config)) == [("forbidden", ("plugin", "core.desk"), 1)]


def test_a_qualified_forbidden_source_fires_only_for_imports_from_that_subtree():
    m = model(
        ("app.core.desk.cast", "app.plugin.language"),
        ("app.core.ports.port", "app.plugin.language"),
    )
    config = Config(
        allowed={"core": ("plugin",), "plugin": ()},
        forbidden=(Forbidden("core.desk", "plugin"),),
    )

    report = check(m, config)

    [problem] = report.problems
    assert (problem.kind, problem.components, problem.count) == (
        "forbidden",
        ("core.desk", "plugin"),
        1,
    )
    assert [i.importer for i in problem.imports] == ["app.core.desk.cast"]
    assert not [m for m in notices(report) if "has no modules" in m]


@pytest.mark.parametrize(
    ("config", "where", "name"),
    [
        (
            Config(allowed={"plugin": ("core.portz",), "core": ()}),
            "[archview.allowed.plugin]",
            "core.portz",
        ),
        (
            Config(allowed={"plugin": ("nothing.ports",), "core": ()}),
            "[archview.allowed.plugin]",
            "nothing.ports",
        ),
        (
            Config(forbidden=(Forbidden("plugin", "core.portz"),)),
            "[archview.forbidden]",
            "core.portz",
        ),
        (
            Config(forbidden=(Forbidden("core.portz", "plugin"),)),
            "[archview.forbidden]",
            "core.portz",
        ),
        (
            Config(forbidden=(Forbidden("nothing.x", "plugin"),)),
            "[archview.forbidden]",
            "nothing.x",
        ),
    ],
)
def test_a_qualified_name_that_places_nowhere_is_a_config_error(config, where, name):
    with pytest.raises(ConfigError) as error:
        check(model(PORTS, DESK), replace(config, path="archview.toml"))

    message = str(error.value)
    assert message.startswith("archview.toml: ")
    assert where in message
    assert repr(name) in message


def test_a_qualified_name_must_lie_in_the_component_it_starts_with():
    """`[components]` can move a module out of the directory it sits in."""
    config = Config(
        allowed={"plugin": ("core.desk",), "core": (), "desk": ()},
        components={"desk": ("app.core.desk",)},
    )

    with pytest.raises(ConfigError, match="belongs to desk"):
        check(model(PORTS, DESK), config)


def test_a_dotted_outside_name_in_typescript_stays_an_outside_name():
    """npm names may hold a dot (`chart.js`); only Python squashes every outside name."""
    m = model(("web/plugin/a.ts", "web/core/ports/p.ts"), sep="/")

    report = check(m, Config(forbidden=(Forbidden("plugin", "chart.js"),)))

    assert report.problems == ()


def test_a_qualified_grant_in_typescript():
    m = model(
        ("web/plugin/a.ts", "web/core/ports/p.ts"),
        ("web/plugin/a.ts", "web/core/desk/c.ts"),
        sep="/",
    )

    report = check(m, Config(allowed={"plugin": ("core.ports",), "core": ()}))

    assert kinds(report) == [("not_allowed", ("plugin", "core.desk"), 1)]


def test_a_nested_scope_takes_qualified_names_too():
    m = model(
        ("app.svc.plugin.language", "app.svc.core.ports.port"),
        ("app.svc.plugin.images", "app.svc.core.desk.cast"),
    )
    config = Config(
        allowed={"plugin": ("core",), "core": ()}, forbidden=(Forbidden("plugin", "core.desk"),)
    )

    report = check_scope(m, "app.svc", config)

    assert kinds(report) == [("forbidden", ("plugin", "core.desk"), 1)]
    assert not [m for m in notices(report) if "not a child" in m]


def test_layers_take_qualified_names():
    m = model(
        ("app.core.desk.cast", "app.plugin.language"), ("app.core.ports.port", "app.plugin.x")
    )
    config = Config(
        allowed={"core": ("plugin",), "plugin": ()}, layers=(("plugin",), ("core.desk",))
    )

    report = check(m, config)

    assert kinds(report) == [("forbidden", ("core.desk", "plugin"), 1)]
    assert report.problems[0].rule == "archview.layers"
    assert not [m for m in notices(report) if "has no modules" in m]


# ---------- both ends in one component (ADR 0037) ----------

INSIDE = ("app.core.desk.cast", "app.core.ports.port")


@pytest.mark.parametrize(
    ("source", "target"),
    [
        ("core.desk", "core.ports"),
        ("core.desk.cast", "core.desk"),
        ("core.desk", "core"),
        ("core", "core.ports"),
        ("core", "core"),
    ],
)
def test_a_forbidden_rule_inside_one_component_is_a_config_error(source, target):
    """`check` drops an import inside a component, so the rule would never fire."""
    config = Config(forbidden=(Forbidden(source, target),), path="archview.toml")

    with pytest.raises(ConfigError) as error:
        check(model(INSIDE, PORTS), config)

    message = str(error.value)
    assert message.startswith("archview.toml: [[archview.forbidden]] ")
    assert f"from = {source!r}, to = {target!r}" in message
    assert "both ends are in core" in message
    assert "a rules file inside core" in message


@pytest.mark.parametrize("key", ["layers", "independent"])
def test_layers_and_independent_inside_one_component_are_a_config_error(key):
    """The message names the list: there is no `from` or `to` in the file to look for."""
    lists = {
        "layers": {"layers": (("core.ports",), ("core.desk",))},
        "independent": {"independent": (("core.ports", "core.desk"),)},
    }

    with pytest.raises(ConfigError) as error:
        check(model(INSIDE), Config(**lists[key]))

    message = str(error.value)
    assert message.startswith(f"[archview.{key}] ")
    assert "'core.desk'" in message and "'core.ports'" in message
    assert "both ends are in core" in message


def test_a_component_listed_twice_in_layers_is_no_rule_against_itself():
    config = Config(layers=(("plugin",), ("core",), ("core",)))

    assert check(model(PORTS), config).problems == ()


def test_a_rule_from_an_unknown_name_to_itself_still_says_the_name_is_unknown():
    """The typo is the thing to fix, and there is no component to put a rules file in."""
    report = check(model(INSIDE), Config(forbidden=(Forbidden("ghost", "ghost"),)))

    assert "[archview.forbidden] names 'ghost', which has no modules" in notices(report)


def test_a_nested_rules_file_takes_the_rule_its_parent_refuses():
    """What the message tells the reader to do has to work."""
    config = Config(forbidden=(Forbidden("desk", "ports"),))

    report = check_scope(model(INSIDE, PORTS), "app.core", config)

    assert kinds(report) == [("forbidden", ("desk", "ports"), 1)]


def test_a_nested_rules_file_refuses_a_rule_inside_one_of_its_own_children():
    config = Config(forbidden=(Forbidden("core.desk", "core.ports"),), path="svc/archview.toml")
    m = model(("app.svc.core.desk.cast", "app.svc.core.ports.port"))

    with pytest.raises(ConfigError, match=r"^svc/archview\.toml: .*both ends are in core"):
        check_scope(m, "app.svc", config)


def test_the_wildcard_source_leaves_out_the_component_the_target_is_part_of():
    """`*` is every other component: `core` may use its own parts."""
    config = Config(forbidden=(Forbidden("*", "core.ports"),))

    assert kinds(check(model(INSIDE, PORTS), config)) == [
        ("forbidden", ("plugin", "core.ports"), 1)
    ]


def test_a_component_may_share_its_name_with_the_outside_package_it_wraps():
    """`to` is the package there, so the rule can fire and is kept."""
    m = model(("app.plugin.language", "app.openai.types"))
    m = replace(
        m,
        nodes=(*m.nodes, Node("openai", None, "external")),
        imports=(
            *m.imports,
            Import("app.openai.types", "openai", "app/openai/types.py", 1, "import openai"),
        ),
    )

    report = check(m, Config(forbidden=(Forbidden("openai.types", "openai"),)))

    assert kinds(report) == [("forbidden", ("openai.types", "openai"), 1)]


def test_a_nested_file_knows_the_outside_packages_the_rest_of_the_project_imports():
    """Here the wrapper keeps the ban: only code outside the scope imports the package."""
    m = model(("app.svc.plugin.language", "app.svc.openai.types"), ("app.other.x", "app.svc.core"))
    m = replace(
        m,
        nodes=(*m.nodes, Node("openai", None, "external")),
        imports=(*m.imports, Import("app.other.x", "openai", "app/other/x.py", 2, "import openai")),
    )

    report = check_scope(m, "app.svc", Config(forbidden=(Forbidden("openai.types", "openai"),)))

    assert report.problems == ()


def test_a_component_granted_a_part_of_itself_is_a_config_error():
    """It reads as a limit on what `core` may import in `core`, and limits nothing."""
    config = Config(allowed={"core": ("core.ports",)}, path="archview.toml")

    with pytest.raises(ConfigError) as error:
        check(model(INSIDE), config)

    message = str(error.value)
    assert message.startswith("archview.toml: [archview.allowed.core] ")
    assert "'core.ports'" in message
    assert "a rules file inside core" in message


def test_a_component_granted_itself_whole_still_passes():
    """It limits nothing and does not look as if it did."""
    assert check(model(INSIDE), Config(allowed={"core": ("core",)})).problems == ()
