"""Deriving the view for a root: aggregation, cycles, layers, metrics."""

from dataclasses import replace

from archview.model.graph import Import, Node
from archview.model.view import build_view, tangled_packages
from tests.builders import model, model_with_external


def test_aggregates_imports_between_children_of_the_root_into_one_counted_edge():
    m = model(
        ("pkg.api.routes", "pkg.domain.model"),
        ("pkg.api.views", "pkg.domain.model"),
    )

    view = build_view(m, "pkg")

    assert [(e.source, e.target, e.count) for e in view.edges] == [("pkg.api", "pkg.domain", 2)]


def test_lists_each_child_of_the_root_as_a_node_with_its_module_count():
    m = model(
        ("pkg.api.routes", "pkg.domain.model"),
        ("pkg.api.views", "pkg.domain.model"),
    )

    view = build_view(m, "pkg")

    assert [(n.id, n.name, n.kind, n.module_count) for n in view.nodes] == [
        ("pkg.api", "api", "package", 2),
        ("pkg.domain", "domain", "package", 1),
    ]


def test_marks_the_nodes_and_edges_that_take_part_in_a_cycle():
    m = model(
        ("pkg.a.x", "pkg.b.y"),
        ("pkg.b.y", "pkg.a.x"),
        ("pkg.a.x", "pkg.c.z"),
    )

    view = build_view(m, "pkg")

    assert view.cycles == (("pkg.a", "pkg.b"),)
    assert {n.id for n in view.nodes if n.in_cycle} == {"pkg.a", "pkg.b"}
    assert {(e.source, e.target) for e in view.edges if e.in_cycle} == {
        ("pkg.a", "pkg.b"),
        ("pkg.b", "pkg.a"),
    }


def test_layers_importers_above_the_packages_they_import():
    m = model(
        ("pkg.api.routes", "pkg.services.pricing"),
        ("pkg.services.pricing", "pkg.domain.model"),
    )

    view = build_view(m, "pkg")

    assert {n.name: n.layer for n in view.nodes} == {"api": 0, "services": 1, "domain": 2}


def test_the_boxes_of_a_tangle_get_rows_of_their_own():
    m = model(
        ("pkg.a.x", "pkg.b.y"),
        ("pkg.a.x", "pkg.b.z"),
        ("pkg.b.y", "pkg.a.x"),
        ("pkg.b.y", "pkg.c.z"),
    )

    view = build_view(m, "pkg")

    assert {n.name: n.layer for n in view.nodes} == {"a": 0, "b": 1, "c": 2}
    assert [(e.source, e.target) for e in view.edges if e.against] == [("pkg.b", "pkg.a")]
    assert all(e.in_cycle for e in view.edges if e.target != "pkg.c")


def test_an_implied_line_is_not_a_main_line():
    m = model(
        ("pkg.a.x", "pkg.b.y"),
        ("pkg.b.y", "pkg.c.z"),
        ("pkg.a.x", "pkg.c.z"),
    )

    view = build_view(m, "pkg")

    assert {(e.source[4:], e.target[4:]): e.main for e in view.edges} == {
        ("a", "b"): True,
        ("a", "c"): False,
        ("b", "c"): True,
    }


def test_a_line_against_the_flow_is_not_a_main_line():
    view = build_view(model(("pkg.a.x", "pkg.b.y"), ("pkg.b.y", "pkg.a.x")), "pkg")

    assert [(e.source, e.against, e.main) for e in view.edges] == [
        ("pkg.a", True, False),
        ("pkg.b", False, True),
    ]


def test_counts_fan_in_and_fan_out_per_node():
    m = model(
        ("pkg.api.routes", "pkg.domain.model"),
        ("pkg.api.views", "pkg.domain.model"),
        ("pkg.services.pricing", "pkg.domain.model"),
    )

    view = build_view(m, "pkg")

    fan = {n.name: (n.fan_in, n.fan_out) for n in view.nodes}
    assert fan == {"api": (0, 2), "domain": (3, 0), "services": (0, 1)}


def test_keeps_the_concrete_imports_behind_each_edge():
    m = model(
        ("pkg.api.routes", "pkg.domain.model"),
        ("pkg.api.views", "pkg.domain.model"),
    )

    view = build_view(m, "pkg")

    behind = [(i.importer, i.imported, i.file, i.line) for i in view.edges[0].imports]
    assert behind == [
        ("pkg.api.routes", "pkg.domain.model", "pkg/api/routes.py", 1),
        ("pkg.api.views", "pkg.domain.model", "pkg/api/views.py", 2),
    ]


def test_a_package_is_tangled_when_a_cycle_sits_anywhere_inside_it():
    m = model(
        ("pkg.core.a.x", "pkg.core.b.y"),
        ("pkg.core.b.y", "pkg.core.a.x"),
        ("pkg.api.routes", "pkg.core.a.x"),
    )

    assert tangled_packages(m) == frozenset({"pkg", "pkg.core"})


def test_computes_instability_abstractness_distance_and_zone_per_node():
    m = model(
        ("pkg.api.routes", "pkg.domain.order"),
        ("pkg.api.views", "pkg.domain.ports"),
        ("pkg.infra.db", "pkg.domain.ports"),
    )
    m = replace(m, nodes=tuple(replace(n, abstract=n.id == "pkg.domain.ports") for n in m.nodes))

    view = build_view(m, "pkg")

    got = {n.name: (n.instability, n.abstractness, n.distance, n.zone) for n in view.nodes}
    assert got == {
        "api": (1.0, 0.0, 0.0, "main_sequence"),
        "domain": (0.0, 0.5, 0.5, "pain"),
        "infra": (1.0, 0.0, 0.0, "main_sequence"),
    }


def test_a_bare_init_counts_as_a_module_but_not_towards_abstractness():
    m = model(("pkg.core.a", "pkg.ports.store"), ("pkg.core.b", "pkg.ports.store"))
    bare = replace(
        m,
        nodes=tuple(
            replace(n, file="pkg/ports/__init__.py", bare=True)
            if n.id == "pkg.ports"
            else replace(n, abstract=n.id == "pkg.ports.store")
            for n in m.nodes
        ),
    )

    ports = next(n for n in build_view(bare, "pkg").nodes if n.name == "ports")

    assert (ports.abstractness, ports.distance, ports.zone) == (1.0, 0.0, "main_sequence")
    assert ports.abstract  # every module that holds code is
    assert ports.module_count == 2


def test_marks_edges_to_abstractions_and_edges_only_for_type_checkers():
    m = model(("pkg.api.routes", "pkg.domain.ports"), ("pkg.api.routes", "pkg.infra.db"))
    m = replace(
        m,
        nodes=tuple(replace(n, abstract=n.id == "pkg.domain.ports") for n in m.nodes),
        imports=tuple(replace(i, type_checking=i.imported == "pkg.infra.db") for i in m.imports),
    )

    edges = {e.target: (e.abstract, e.type_checking) for e in build_view(m, "pkg").edges}

    assert edges == {"pkg.domain": (True, False), "pkg.infra": (False, True)}


def test_shows_external_packages_as_boxes_only_when_asked():
    m = model(("pkg.api.routes", "fastapi"), ("pkg.api.routes", "pkg.domain.order"))
    m = replace(
        m,
        project="pkg",
        nodes=tuple(
            replace(n, kind="external", parent=None, file=None) if n.id == "fastapi" else n
            for n in m.nodes
        ),
    )

    assert [n.name for n in build_view(m, "pkg").nodes] == ["api", "domain"]
    view = build_view(m, "pkg", externals=True)
    assert [(n.name, n.kind) for n in view.nodes] == [
        ("api", "package"),
        ("domain", "package"),
        ("fastapi", "external"),
    ]
    assert ("pkg.api", "fastapi") in {(e.source, e.target) for e in view.edges}


def test_keep_pulls_a_named_external_into_a_view_without_externals():
    m = model_with_external()

    view = build_view(m, "shop", externals=False, keep=frozenset({"openai"}))

    assert "openai" in [n.id for n in view.nodes]
    assert ("shop.llm", "openai") in [(e.source, e.target) for e in view.edges]


def test_keep_does_not_pull_in_other_externals():
    m = model_with_external()

    view = build_view(m, "shop", externals=False, keep=frozenset({"anthropic"}))

    assert "openai" not in [n.id for n in view.nodes]


def test_keep_ignores_a_name_that_is_not_actually_external():
    m = model_with_external()

    view = build_view(m, "shop", externals=False, keep=frozenset({"shop.api"}))

    assert [n.id for n in view.nodes] == ["shop.api", "shop.llm"]


def test_an_empty_keep_leaves_a_default_view_unchanged():
    m = model_with_external()

    assert build_view(m, "shop") == build_view(m, "shop", keep=frozenset())


def test_slash_separated_ids_with_dotted_file_names_are_their_own_nodes():
    m = model(
        ("app/api/routes.ts", "app/domain/order.ts"),
        ("app/api/Button.web.tsx", "app/api/Button.tsx"),
        sep="/",
    )

    top = build_view(m, "app")
    api = build_view(m, "app/api")

    assert [(e.source, e.target, e.count) for e in top.edges] == [("app/api", "app/domain", 1)]
    assert [n.name for n in api.nodes] == ["Button.tsx", "Button.web.tsx", "routes.ts"]
    assert [(e.source, e.target) for e in api.edges] == [
        ("app/api/Button.web.tsx", "app/api/Button.tsx")
    ]


def test_tangled_packages_are_found_with_slash_separated_ids():
    m = model(("app/a/x.ts", "app/b/y.ts"), ("app/b/y.ts", "app/a/x.ts"), sep="/")

    assert tangled_packages(m) == frozenset({"app"})


SHOP_ROOT = model(("shop.wiring", "shop.services.orders"), ("shop.services.orders", "shop.paths"))


def test_folding_counts_a_packages_own_modules_as_one_child_named_after_it():
    view = build_view(SHOP_ROOT, "shop", fold=True)

    assert [(n.id, n.name, n.module_count) for n in view.nodes] == [
        ("shop", "shop", 2),
        ("shop.services", "services", 1),
    ]
    assert [(e.source, e.target) for e in view.edges] == [
        ("shop", "shop.services"),
        ("shop.services", "shop"),
    ]
    assert view.cycles == (("shop", "shop.services"),)


def test_without_folding_each_own_module_is_a_child_of_its_own():
    view = build_view(SHOP_ROOT, "shop")

    assert [n.id for n in view.nodes] == ["shop.paths", "shop.services", "shop.wiring"]
    assert view.cycles == ()


def test_folding_a_package_with_no_own_modules_changes_nothing():
    m = model(("pkg.a.x", "pkg.b.y"))

    assert build_view(m, "pkg", fold=True) == build_view(m, "pkg")


def test_folding_takes_in_the_package_module_when_an_import_touches_it():
    m = model(("pkg.a.x", "pkg.b.y"))
    init = Node("pkg", None, "package", "pkg/__init__.py")
    m = replace(
        m,
        nodes=tuple(init if n.id == "pkg" else n for n in m.nodes),
        imports=(*m.imports, Import("pkg.b.y", "pkg", "pkg/b/y.py", 3, "import pkg")),
    )

    view = build_view(m, "pkg", fold=True)

    assert [(n.id, n.module_count) for n in view.nodes] == [("pkg", 1), ("pkg.a", 1), ("pkg.b", 1)]
    assert [(e.source, e.target) for e in view.edges] == [("pkg.a", "pkg.b"), ("pkg.b", "pkg")]
