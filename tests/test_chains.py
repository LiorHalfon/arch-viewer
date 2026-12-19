"""The chains of imports from one place to another (ADR 0035)."""

from dataclasses import replace

from archview.model.chains import chains, on_the_way
from archview.model.graph import Import
from archview.model.names import within
from tests.builders import model


def below(name):
    return lambda module: within(module, name, ".")


def found(m, source, target):
    return [
        [c[0].importer, *(i.imported for i in c)]
        for c in chains(m.imports, below(source), below(target))
    ]


def test_a_chain_starts_with_the_import_that_leaves_the_source():
    m = model(
        ("app.api.routes", "app.billing.invoice"),
        ("app.billing.invoice", "app.billing.store"),
        ("app.billing.store", "app.db.session"),
    )

    assert found(m, "app.api", "app.db") == [
        ["app.api.routes", "app.billing.invoice", "app.billing.store", "app.db.session"]
    ]


def test_a_direct_import_is_no_chain():
    m = model(("app.api.routes", "app.db.session"))

    assert found(m, "app.api", "app.db") == []


def test_every_import_that_leads_there_has_its_own_shortest_chain():
    m = model(
        ("app.api.users", "app.billing.invoice"),
        ("app.api.routes", "app.web.forms"),
        ("app.web.forms", "app.billing.invoice"),
        ("app.billing.invoice", "app.db.session"),
        ("app.api.routes", "app.text.words"),
    )

    assert found(m, "app.api", "app.db") == [
        ["app.api.users", "app.billing.invoice", "app.db.session"],
        ["app.api.routes", "app.web.forms", "app.billing.invoice", "app.db.session"],
    ]


def test_a_chain_never_passes_through_either_end():
    m = model(
        ("app.api.routes", "app.web.forms"),
        ("app.web.forms", "app.api.users"),
        ("app.api.users", "app.billing.invoice"),
        ("app.billing.invoice", "app.db.session"),
        ("app.db.session", "app.db.models"),
    )

    assert found(m, "app.api", "app.db") == [
        ["app.api.users", "app.billing.invoice", "app.db.session"]
    ]


def test_a_cycle_on_the_way_is_walked_once():
    m = model(
        ("app.api.routes", "app.billing.invoice"),
        ("app.billing.invoice", "app.web.forms"),
        ("app.web.forms", "app.billing.invoice"),
        ("app.web.forms", "app.db.session"),
    )

    assert found(m, "app.api", "app.db") == [
        ["app.api.routes", "app.billing.invoice", "app.web.forms", "app.db.session"]
    ]


def test_a_cycle_that_leads_nowhere_is_not_a_chain():
    m = model(
        ("app.api.routes", "app.billing.invoice"),
        ("app.billing.invoice", "app.web.forms"),
        ("app.web.forms", "app.billing.invoice"),
        ("app.other.x", "app.db.session"),
    )

    assert found(m, "app.api", "app.db") == []


def test_equally_short_chains_are_settled_by_name():
    m = model(
        ("app.api.routes", "app.billing.invoice"),
        ("app.billing.invoice", "app.q.hop"),
        ("app.billing.invoice", "app.p.hop"),
        ("app.q.hop", "app.db.session"),
        ("app.p.hop", "app.db.session"),
    )

    assert found(m, "app.api", "app.db") == [
        ["app.api.routes", "app.billing.invoice", "app.p.hop", "app.db.session"]
    ]


def test_an_import_written_twice_starts_two_chains_that_go_on_by_the_first_line():
    m = model(
        ("app.api.routes", "app.billing.invoice"),
        ("app.billing.invoice", "app.db.session"),
    )
    again = [replace(i, line=i.line + 40) for i in m.imports]

    got = chains([*again, *m.imports], below("app.api"), below("app.db"))

    assert [[i.line for i in c] for c in got] == [[1, 2], [41, 2]]


def test_a_source_that_holds_the_target_leads_nowhere():
    m = model(
        ("app.api.routes", "app.billing.invoice"),
        ("app.billing.invoice", "app.api.session"),
    )

    assert found(m, "app.api", "app.api.session") == []


def test_no_imports_no_chains():
    none: tuple[Import, ...] = ()

    assert chains(none, below("a"), below("b")) == ()


def ways(m, source, target):
    got = on_the_way(m.imports, below(source), below(target))
    return sorted((i.importer, i.imported) for i in got)


def test_every_way_there_counts_and_what_no_way_runs_over_does_not():
    m = model(
        ("app.api.routes", "app.billing.invoice"),
        ("app.billing.invoice", "app.db.session"),
        ("app.billing.invoice", "app.web.forms"),
        ("app.web.forms", "app.db.session"),
        ("app.billing.old", "app.billing.invoice"),  # nothing in api gets to it
        ("app.billing.invoice", "app.text.words"),  # leads nowhere
        ("app.db.session", "app.db.models"),  # already there
        ("app.api.users", "app.api.routes"),  # has not left yet
        ("app.api.users", "app.db.session"),  # direct
    )

    assert ways(m, "app.api", "app.db") == [
        ("app.api.routes", "app.billing.invoice"),
        ("app.billing.invoice", "app.db.session"),
        ("app.billing.invoice", "app.web.forms"),
        ("app.web.forms", "app.db.session"),
    ]


def test_every_step_of_every_chain_is_on_the_way():
    m = model(
        ("app.api.routes", "app.billing.invoice"),
        ("app.billing.invoice", "app.web.forms"),
        ("app.web.forms", "app.billing.invoice"),
        ("app.web.forms", "app.db.session"),
    )
    steps = {i for c in chains(m.imports, below("app.api"), below("app.db")) for i in c}

    assert steps <= on_the_way(m.imports, below("app.api"), below("app.db"))
