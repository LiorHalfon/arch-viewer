"""Drawing a package costs what is inside it, not what the whole project holds (A14).

The tests count how often a node, an import or a warning of the model is read, so they say
the same on a slow machine as on a fast one.
"""

from collections import Counter
from dataclasses import fields, replace

import pytest

from archview.model.filter import without_names
from archview.model.graph import ExtractionWarning, Import, Model, Node
from archview.model.query import all_cycles
from archview.model.view import build_view, tangled_packages
from archview.project import open_project
from archview.server import state as viewer
from archview.server.snapshot import answers
from tests.builders import model

READS = Counter()


def _counting(cls):
    """`cls`, adding to `READS` each time one of its attributes is read."""

    class Counting(cls):
        __slots__ = ()

        def __getattribute__(self, name):
            READS[cls.__name__] += 1
            return super().__getattribute__(name)

    return lambda item: Counting(**{f.name: getattr(item, f.name) for f in fields(cls)})


def counted(m: Model) -> Model:
    """`m`, with every read of its nodes, imports and warnings counted."""
    node, imported, warning = map(_counting, (Node, Import, ExtractionWarning))
    return replace(
        m,
        nodes=tuple(map(node, m.nodes)),
        imports=tuple(map(imported, m.imports)),
        warnings=tuple(map(warning, m.warnings)),
    )


def project_of(packages: int) -> Model:
    """`app` with that many alike packages. Each one's `a` imports its own `b`, the next
    package's `a` and a third-party package."""
    names = [f"app.p{n:03d}" for n in range(packages)]
    m = model(
        *((f"{p}.a", f"{p}.b") for p in names),
        *((f"{p}.a", f"{q}.a") for p, q in zip(names, [*names[1:], names[0]], strict=True)),
        *((f"{p}.a", "vendor") for p in names),
    )
    nodes = (Node("vendor", None, "external") if n.id == "vendor" else n for n in m.nodes)
    return counted(replace(m, nodes=tuple(nodes)))


def reads_to_draw_one_package(m: Model, **options) -> Counter:
    build_view(m, "app", externals=True)  # what is worked out once for the whole model
    READS.clear()
    view = build_view(m, "app.p003", **options)
    assert len(view.nodes) >= 1
    return Counter(READS)


@pytest.mark.parametrize("options", [{}, {"externals": True}, {"fold": True}])
def test_a_package_takes_as_many_reads_in_a_big_project_as_in_a_small_one(options):
    small = reads_to_draw_one_package(project_of(5), **options)
    big = reads_to_draw_one_package(project_of(50), **options)

    assert big == small


@pytest.mark.parametrize("every_view", [tangled_packages, all_cycles])
def test_every_view_of_twice_the_project_takes_twice_the_reads(every_view):
    def reads(packages):
        m = project_of(packages)
        READS.clear()
        every_view(m)
        return READS.total()

    assert reads(80) < 2.2 * reads(40)


def test_finding_tangled_packages_orders_nothing(monkeypatch):
    m = model(
        ("pkg.core.a.x", "pkg.core.b.y"),
        ("pkg.core.b.y", "pkg.core.a.x"),
        ("pkg.api.routes", "pkg.core.a.x"),
    )

    def ordered(*_):
        raise AssertionError("the order of a view is not needed to find its cycles")

    monkeypatch.setattr("archview.model.view.find_flow", ordered)

    assert tangled_packages(m) == frozenset({"pkg", "pkg.core"})


def test_a_snapshot_of_twice_the_project_takes_twice_the_reads(tmp_path, monkeypatch):
    monkeypatch.setattr(
        viewer, "open_project", lambda *a, **k: _with_counted_model(open_project(*a, **k))
    )

    def reads(packages):
        repo = tmp_path / f"of{packages}"
        for n in range(packages):
            folder = repo / "app" / f"p{n:03d}"
            folder.mkdir(parents=True)
            (folder / "__init__.py").write_text("")
            (folder / "a.py").write_text(
                f"import importlib\nimport vendor\nfrom app.p{n:03d} import b\n"
                f"importlib.import_module(vendor.name)\n"
            )
            (folder / "b.py").write_text("")
        (repo / "app" / "__init__.py").write_text("")
        state = viewer.ViewerState(repo)
        READS.clear()
        baked = answers(state)
        assert baked["view?externals=true&root=app.p003"]["edges"]
        assert baked["source?module=app.p003.a"]["warnings"]
        return READS.total()

    assert reads(40) < 2.2 * reads(20)


def _with_counted_model(project):
    return replace(project, model=counted(project.model))


def test_a_model_made_from_a_drawn_one_is_drawn_afresh():
    pairs = [("pkg.a.x", "pkg.b.y"), ("pkg.b.y", "pkg.c.z")]
    drawn = model(*pairs)
    build_view(drawn, "pkg")

    smaller = without_names(drawn, ["pkg.c"])

    assert [n.id for n in build_view(smaller, "pkg").nodes] == ["pkg.a", "pkg.b"]
    assert build_view(smaller, "pkg") == build_view(without_names(model(*pairs), ["pkg.c"]), "pkg")


def test_drawing_a_model_leaves_it_equal_to_one_never_drawn():
    drawn = model(("pkg.a.x", "pkg.b.y"))
    build_view(drawn, "pkg")

    assert drawn == model(("pkg.a.x", "pkg.b.y"))
    assert "pkg.a.x" in repr(drawn) and repr(drawn) == repr(model(("pkg.a.x", "pkg.b.y")))
