"""A `forbidden` rule that follows indirect imports: `indirect = true` (ADR 0035)."""

from dataclasses import replace

import pytest

from archview.model.graph import Node
from archview.rules.baseline import apply_baseline, baseline_of
from archview.rules.check import check
from archview.rules.config import Config, ConfigError, Exemption, Forbidden
from archview.rules.rules_file import parse_config
from archview.rules.scopes import check_scope
from tests.builders import model

CHAINED = model(
    ("app.api.routes", "app.billing.invoice"),
    ("app.billing.invoice", "app.billing.store"),
    ("app.billing.store", "app.db.session"),
)
NO_DB = Forbidden("api", "db", indirect=True)


def rules(*forbidden, **fields):
    return Config(forbidden=forbidden, **fields)


def outside(m, *names):
    """`m` with `names` as packages outside the project."""
    nodes = tuple(Node(n.id, None, "external") if n.id in names else n for n in m.nodes)
    return replace(m, project="app", nodes=nodes)


def seen(report):
    return [(p.kind, p.components, [steps(c) for c in p.chains]) for p in report.problems]


def steps(chain):
    return [chain[0].importer, *(i.imported for i in chain)]


# ---------- the rules file ----------


def test_indirect_is_read_and_is_off_by_default():
    config = parse_config(
        {"forbidden": [{"from": "api", "to": "db", "indirect": True}, {"from": "a", "to": "b"}]}
    )

    assert config.forbidden == (NO_DB, Forbidden("a", "b"))
    assert not config.forbidden[1].indirect


def test_indirect_must_be_true_or_false():
    with pytest.raises(ConfigError, match=r"\[\[archview\.forbidden\]\] indirect must be true or"):
        parse_config({"forbidden": [{"from": "api", "to": "db", "indirect": "yes"}]})


def test_a_typo_in_indirect_is_caught():
    with pytest.raises(ConfigError, match="did you mean 'indirect'"):
        parse_config({"forbidden": [{"from": "api", "to": "db", "indirekt": True}]})


def test_indirect_between_the_packages_of_a_workspace_is_refused():
    rule = {"from": "plugin", "to": "core", "indirect": True}

    with pytest.raises(ConfigError, match=r"\[\[archview\.workspace\.forbidden\]\].*only direct"):
        parse_config({"workspace": {"packages": ["a"], "forbidden": [rule]}})


@pytest.mark.parametrize(("source", "target"), [("a.x", "a.y"), ("a", "a.y"), ("a", "a")])
def test_indirect_between_parts_of_one_component_is_refused(source, target):
    m = model(("app.a.x", "app.b.z"), ("app.b.z", "app.a.y"))

    with pytest.raises(ConfigError, match="both ends are in a"):
        check(m, rules(Forbidden(source, target, indirect=True)))


# ---------- the check ----------


def test_a_plain_forbidden_rule_still_sees_direct_imports_only():
    assert check(CHAINED, rules(Forbidden("api", "db"))).problems == ()


def test_an_import_that_leads_to_the_target_breaks_the_rule():
    report = check(CHAINED, rules(NO_DB))

    [problem] = report.problems
    assert (problem.kind, problem.rule, problem.components) == (
        "forbidden",
        "archview.forbidden",
        ("api", "db"),
    )
    assert [steps(c) for c in problem.chains] == [
        ["app.api.routes", "app.billing.invoice", "app.billing.store", "app.db.session"]
    ]
    assert problem.count == 1
    assert [i.imported for i in problem.imports] == ["app.billing.invoice"]
    assert "api must never reach db" in problem.hint
    assert report.failed


def test_direct_and_indirect_imports_are_two_problems_direct_first():
    m = model(
        ("app.api.routes", "app.billing.invoice"),
        ("app.billing.invoice", "app.db.session"),
        ("app.api.users", "app.db.session"),
    )

    assert seen(check(m, rules(NO_DB))) == [
        ("forbidden", ("api", "db"), []),
        (
            "forbidden",
            ("api", "db"),
            [["app.api.routes", "app.billing.invoice", "app.db.session"]],
        ),
    ]


def test_allowed_imports_along_the_chain_do_not_excuse_it():
    allowed = {"api": ("billing",), "billing": ("db",), "db": ()}

    assert [p.kind for p in check(CHAINED, rules(NO_DB, allowed=allowed)).problems] == ["forbidden"]


def test_a_package_outside_the_project_can_be_the_target():
    m = outside(model(("app.core.x", "app.llm.client"), ("app.llm.client", "openai")), "openai")

    assert seen(check(m, rules(Forbidden("core", "openai", indirect=True)))) == [
        ("forbidden", ("core", "openai"), [["app.core.x", "app.llm.client", "openai"]])
    ]


def test_a_target_nothing_imports_is_the_ban_working():
    report = check(CHAINED, rules(Forbidden("api", "openai", indirect=True)))

    assert report.problems == ()
    assert not [w for w in report.warnings if w.kind == "unknown_component"]


def test_each_end_can_name_part_of_a_component():
    m = model(
        ("app.api.admin", "app.billing.invoice"),
        ("app.api.routes", "app.billing.invoice"),
        ("app.billing.invoice", "app.db.session"),
        ("app.billing.invoice", "app.db.models"),
    )

    assert seen(check(m, rules(Forbidden("api.routes", "db.session", indirect=True)))) == [
        (
            "forbidden",
            ("api.routes", "db.session"),
            [["app.api.routes", "app.billing.invoice", "app.db.session"]],
        )
    ]


def test_components_made_of_patterns_are_the_ends():
    config = rules(
        Forbidden("web", "storage", indirect=True),
        components={"web": ("app.api",), "storage": ("app.db",)},
    )

    assert [p.components for p in check(CHAINED, config).problems] == [("web", "storage")]


def test_the_same_rule_twice_is_one_problem():
    assert len(check(CHAINED, rules(NO_DB, NO_DB)).problems) == 1


def test_a_chain_at_runtime_is_shown_before_a_type_only_one():
    m = model(
        ("app.api.a", "app.billing.types"),
        ("app.billing.types", "app.db.session"),
        ("app.api.b", "app.billing.invoice"),
        ("app.billing.invoice", "app.billing.store"),
        ("app.billing.store", "app.db.session"),
    )
    m = replace(m, imports=(replace(m.imports[0], type_checking=True), *m.imports[1:]))

    [problem] = check(m, rules(NO_DB)).problems

    assert [c[0].importer for c in problem.chains] == ["app.api.b", "app.api.a"]


def test_type_only_imports_are_no_chain_when_the_rules_ignore_them():
    m = replace(CHAINED, imports=tuple(replace(i, type_checking=True) for i in CHAINED.imports))

    assert check(m, rules(NO_DB, type_checking_imports="ignore")).problems == ()


def test_switched_off_violations_are_reported_and_do_not_fail():
    report = check(CHAINED, rules(NO_DB, fail_on_violations=False))

    assert [p.fails for p in report.problems] == [False]


def test_a_rule_explains_itself_with_the_two_ends_reasons():
    reasons = {"api": "when the web API changes", "db": "when the storage changes"}

    [problem] = check(CHAINED, rules(NO_DB, change_reason=reasons)).problems

    assert "api may have to change when the storage changes" in problem.reason


# ---------- exceptions ----------


@pytest.mark.parametrize(
    ("importer", "imported"),
    [
        ("app.api.routes", "app.billing.invoice"),
        ("app.billing.invoice", "app.billing.store"),
        ("app.billing.store", "app.db.session"),
    ],
)
def test_an_exception_on_any_step_cuts_the_chain_and_counts_as_used(importer, imported):
    report = check(CHAINED, rules(NO_DB, exceptions=(Exemption(importer, imported, "legacy"),)))

    assert report.problems == ()
    assert not [w for w in report.warnings if w.kind == "unused_exception"]


def test_a_chain_goes_round_an_exception_when_there_is_another_way():
    m = model(
        ("app.api.routes", "app.billing.invoice"),
        ("app.billing.invoice", "app.db.session"),
        ("app.billing.invoice", "app.billing.store"),
        ("app.billing.store", "app.db.session"),
    )
    cut = Exemption("app.billing.invoice", "app.db.session", "legacy")

    [problem] = check(m, rules(NO_DB, exceptions=(cut,))).problems

    assert steps(problem.chains[0])[1:3] == ["app.billing.invoice", "app.billing.store"]


# ---------- baseline ----------


def test_a_baseline_covers_the_imports_that_start_a_chain():
    report = check(CHAINED, rules(NO_DB))

    known = apply_baseline(report, baseline_of(report))

    assert [(p.fails, p.baselined) for p in known.problems] == [(False, 1)]


def test_only_a_new_import_that_leads_there_fails_against_a_baseline():
    before = baseline_of(check(CHAINED, rules(NO_DB)))
    m = model(
        *((i.importer, i.imported) for i in CHAINED.imports),
        ("app.api.users", "app.billing.store"),
    )

    [problem] = apply_baseline(check(m, rules(NO_DB)), before).problems

    assert (problem.fails, problem.baselined, problem.count) == (True, 1, 1)
    assert [steps(c) for c in problem.chains] == [
        ["app.api.users", "app.billing.store", "app.db.session"]
    ]


def test_an_import_on_two_lines_is_listed_twice_and_is_one_baseline_entry():
    again = replace(CHAINED.imports[0], line=40)
    report = check(replace(CHAINED, imports=(*CHAINED.imports, again)), rules(NO_DB))

    [problem] = report.problems
    assert [i.line for i in problem.imports] == [1, 40]
    assert len(baseline_of(report).entries) == 1


# ---------- nested rules files ----------

ROUND_TRIP = model(
    ("app.web.services.stories", "app.stories.make"),
    ("app.stories.make", "app.web.repos.books"),
    ("app.web.repos.books", "app.web.models"),
)


def test_a_nested_rule_follows_a_chain_that_leaves_its_package_and_comes_back():
    rule = Forbidden("services", "repos", indirect=True)

    report = check_scope(ROUND_TRIP, "app.web", rules(rule, scope="app.web"))

    assert seen(report) == [
        (
            "forbidden",
            ("services", "repos"),
            [["app.web.services.stories", "app.stories.make", "app.web.repos.books"]],
        )
    ]


def test_a_nested_rule_reaches_an_outside_package_only_other_code_imports():
    m = outside(
        model(
            ("app.web.services.stories", "app.stories.make"),
            ("app.stories.make", "openai"),
            ("app.web.services.stories", "app.web.models"),
        ),
        "openai",
    )
    rule = Forbidden("services", "openai", indirect=True)

    [problem] = check_scope(m, "app.web", rules(rule, scope="app.web")).problems

    assert steps(problem.chains[0]) == ["app.web.services.stories", "app.stories.make", "openai"]


def test_an_exception_in_a_nested_file_cuts_a_chain_outside_its_package():
    rule = Forbidden("services", "repos", indirect=True)
    cut = Exemption("app.stories.make", "app.web.repos.**", "legacy")

    report = check_scope(ROUND_TRIP, "app.web", rules(rule, exceptions=(cut,), scope="app.web"))

    assert report.problems == ()


# ---------- what a chain may pass through ----------


def test_a_chain_passes_through_a_component_the_rules_ignore():
    report = check(CHAINED, rules(NO_DB, ignored=("billing",)))

    assert [p.components for p in report.problems] == [("api", "db")]


def test_a_planned_import_of_a_whole_package_can_start_or_end_a_chain():
    start = model(("app.api.x", "app.web.y"), ("app.api", "app.billing.invoice"))
    end = model(("app.billing.invoice", "app.db"), ("app.db.session", "app.web.y"))
    m = replace(
        start,
        nodes=tuple({n.id: n for n in (*start.nodes, *end.nodes)}.values()),
        imports=(*start.imports, *end.imports),
    )

    [problem] = check(m, rules(NO_DB)).problems

    assert steps(problem.chains[0]) == ["app.api", "app.billing.invoice", "app.db"]


# ---------- from = "*": every component ----------


def test_from_every_component_follows_chains_to_a_part():
    """The last step lies inside `db`, where no rule between components looks."""
    m = model(("app.api.routes", "app.db.facade"), ("app.db.facade", "app.db.session"))

    assert check(m, rules(Forbidden("*", "db.session"))).problems == ()
    assert seen(check(m, rules(Forbidden("*", "db.session", indirect=True)))) == [
        (
            "forbidden",
            ("api", "db.session"),
            [["app.api.routes", "app.db.facade", "app.db.session"]],
        )
    ]


def test_from_every_component_reports_each_one_that_leads_there():
    report = check(CHAINED, rules(Forbidden("*", "db", indirect=True)))

    assert [(p.components, len(p.chains)) for p in report.problems] == [
        (("api", "db"), 1),
        (("billing", "db"), 0),
    ]


def test_from_every_component_of_a_nested_file_follows_chains_outside_it():
    m = outside(
        model(
            ("app.web.services.stories", "app.stories.make"),
            ("app.stories.make", "openai"),
            ("app.web.services.stories", "app.web.models"),
        ),
        "openai",
    )
    config = rules(Forbidden("*", "openai", indirect=True), scope="app.web")

    assert [p.components for p in check_scope(m, "app.web", config).problems] == [
        ("services", "openai")
    ]


# ---------- a component made of modules below a part ----------

INSIDE = {"adapters": ("app.core.ports.adapters",)}


def test_a_component_below_the_part_a_rule_starts_from_is_still_its_target():
    m = model(("app.core.ports.x", "app.util.y"), ("app.util.y", "app.core.ports.adapters.z"))
    rule = Forbidden("core.ports", "adapters", indirect=True)

    assert [p.components for p in check(m, rules(rule, components=INSIDE)).problems] == [
        ("core.ports", "adapters")
    ]


def test_a_component_below_the_part_a_rule_names_as_target_is_still_its_source():
    m = model(("app.core.ports.adapters.z", "app.util.y"), ("app.util.y", "app.core.ports.x"))
    rule = Forbidden("adapters", "core.ports", indirect=True)

    assert [p.components for p in check(m, rules(rule, components=INSIDE)).problems] == [
        ("adapters", "core.ports")
    ]


# ---------- the runtime chain of one import ----------


def test_an_import_with_a_type_only_and_a_longer_runtime_chain_shows_the_runtime_one():
    m = model(
        ("app.api.routes", "app.billing.invoice"),
        ("app.billing.invoice", "app.db.session"),
        ("app.billing.invoice", "app.billing.store"),
        ("app.billing.store", "app.db.session"),
    )
    typed = replace(m.imports[1], type_checking=True)
    m = replace(m, imports=(m.imports[0], typed, *m.imports[2:]))

    [problem] = check(m, rules(NO_DB)).problems

    assert [steps(c) for c in problem.chains] == [
        ["app.api.routes", "app.billing.invoice", "app.billing.store", "app.db.session"]
    ]


# ---------- what a report says about names and exceptions ----------


def test_an_exception_that_cuts_no_chain_is_still_unused():
    m = model(
        *((i.importer, i.imported) for i in CHAINED.imports),
        ("app.text.words", "app.text.letters"),
        ("app.billing.old", "app.billing.store"),
        ("app.db.session", "app.db.models"),
    )
    stale = [
        Exemption("app.text.words", "app.text.letters", "leads nowhere"),
        Exemption("app.billing.old", "app.billing.store", "api never gets to it"),
        Exemption("app.db.session", "app.db.models", "already there"),
    ]

    report = check(m, rules(NO_DB, exceptions=tuple(stale)))

    assert len([w for w in report.warnings if w.kind == "unused_exception"]) == 3


def test_a_nested_exception_can_name_an_outside_package():
    m = outside(model(("app.web.services.x", "app.make"), ("app.make", "openai")), "openai")
    rule = Forbidden("services", "openai", indirect=True)
    cut = Exemption("app.make", "openai", "legacy")

    report = check_scope(m, "app.web", rules(rule, exceptions=(cut,), scope="app.web"))

    assert report.problems == ()
    assert not [w for w in report.warnings if w.kind == "unused_exception"]


def test_a_nested_exception_covers_a_direct_import_of_an_outside_package():
    m = outside(model(("app.web.services.x", "openai"), ("app.web.a", "app.web.b")), "openai")
    allow = Exemption("services.x", "openai", "legacy")
    config = rules(Forbidden("services", "openai"), exceptions=(allow,), scope="app.web")

    assert check_scope(m, "app.web", config).problems == ()


def test_a_nested_exception_means_its_own_module_before_a_package_of_the_same_name():
    m = outside(model(("app.web.services.x", "redis"), ("app.web.a", "app.web.redis")), "redis")
    allow = Exemption("services.x", "redis", "our own redis module")
    config = rules(Forbidden("services", "redis"), exceptions=(allow,), scope="app.web")

    assert [p.components for p in check_scope(m, "app.web", config).problems] == [
        ("services", "redis")
    ]


def test_a_nested_file_knows_the_names_its_chains_lead_to():
    m = outside(
        model(
            ("app.web", "app.make"),
            ("app.make", "openai"),
            ("app.web.services.x", "app.web.models"),
        ),
        "openai",
    )
    config = rules(
        Forbidden("app.web", "openai", indirect=True),
        change_reason={"openai": "when we replace the provider"},
        scope="app.web",
    )

    report = check_scope(m, "app.web", config)

    assert [p.components for p in report.problems] == [("app.web", "openai")]
    assert not [w for w in report.warnings if w.kind == "unknown_component"]


def test_a_nested_rule_from_an_outside_package_is_still_named():
    m = outside(model(("app.web.a", "app.web.b"), ("app.make", "openai")), "openai")
    config = rules(Forbidden("openai", "a", indirect=True), scope="app.web")

    report = check_scope(m, "app.web", config)

    assert [w.kind for w in report.warnings if "openai" in w.message] == ["unknown_component"]


# ---------- a component named after the outside package it wraps ----------


def wrapped(*edges):
    return outside(model(*edges), "openai")


def test_part_of_a_wrapper_can_be_kept_from_the_package_it_is_named_after():
    m = wrapped(("app.openai.types", "app.util.http"), ("app.util.http", "openai"))

    assert seen(check(m, rules(Forbidden("openai.types", "openai", indirect=True)))) == [
        (
            "forbidden",
            ("openai.types", "openai"),
            [["app.openai.types", "app.util.http", "openai"]],
        )
    ]


def test_a_direct_import_of_that_package_still_breaks_the_rule():
    m = wrapped(("app.openai.types", "openai"))

    assert seen(check(m, rules(Forbidden("openai.types", "openai", indirect=True)))) == [
        ("forbidden", ("openai.types", "openai"), [])
    ]


def test_a_part_of_the_wrapper_can_lead_to_the_package_through_another_part():
    """The chain does not end at the wrapper's own module, but goes on to the package."""
    m = wrapped(
        ("app.openai.types", "app.util.http"),
        ("app.util.http", "app.openai.client"),
        ("app.openai.client", "openai"),
    )
    rule = Forbidden("openai.types", "openai", indirect=True)

    [problem] = [p for p in check(m, rules(rule)).problems if p.kind == "forbidden"]

    assert [steps(c) for c in problem.chains] == [
        ["app.openai.types", "app.util.http", "app.openai.client", "openai"]
    ]


def test_a_part_of_the_wrapper_may_lead_back_to_the_wrapper():
    m = wrapped(
        ("app.openai.types", "app.util.http"),
        ("app.util.http", "app.openai.client"),
        ("app.api.x", "openai"),
    )
    rule = Forbidden("openai.types", "openai", indirect=True)

    assert [p for p in check(m, rules(rule)).problems if p.kind == "forbidden"] == []


def test_for_other_components_the_name_means_both_the_wrapper_and_the_package():
    m = wrapped(
        ("app.api.a", "app.util.wrap"),
        ("app.util.wrap", "app.openai.client"),
        ("app.api.b", "app.web.http"),
        ("app.web.http", "openai"),
    )

    [problem] = check(m, rules(Forbidden("api", "openai", indirect=True))).problems

    assert [steps(c) for c in problem.chains] == [
        ["app.api.a", "app.util.wrap", "app.openai.client"],
        ["app.api.b", "app.web.http", "openai"],
    ]


def test_every_component_includes_the_wrapper_when_the_package_is_the_target():
    m = wrapped(("app.openai.types", "app.util.http"), ("app.util.http", "openai"))

    assert [
        (p.components, len(p.chains))
        for p in check(m, rules(Forbidden("*", "openai", indirect=True))).problems
        if p.kind == "forbidden"
    ] == [(("openai", "openai"), 1), (("util", "openai"), 0)]
