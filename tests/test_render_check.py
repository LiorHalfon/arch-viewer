"""`render/check.py`'s wording for each problem kind (requirement C5)."""

from __future__ import annotations

from dataclasses import replace

from archview.model.graph import Import
from archview.model.metrics import metrics
from archview.render.check import report_to_dict, report_to_text
from archview.rules.report import Problem, Report, and_join


def _problem(kind: str, components: tuple[str, ...]) -> Problem:
    return Problem(
        kind=kind,
        rule="archview.forbidden",
        components=components,
        count=1,
        imports=(),
        hint="invert the dependency",
    )


def test_a_forbidden_problem_is_rendered_as_forbidden_by():
    """The branch inverted `reason = "not allowed by" if kind == "not_allowed" else
    "forbidden by"` to the other way round - a real fix, since the old form would have
    labelled an `outside` problem "forbidden by" - but nothing asserted the "forbidden
    by" wording (a review fix)."""
    report = Report("proj", ("a", "b"), (_problem("forbidden", ("a", "b")),), ())

    text = report_to_text(report)

    assert "FORBIDDEN a -> b (1 import) forbidden by [archview.forbidden]" in text
    assert "not allowed by" not in text


# ---------- indirect imports (ADR 0035) ----------


def _chain(*steps: tuple[str, str]) -> tuple[Import, ...]:
    return tuple(
        Import(a, b, f"{a.replace('.', '/')}.py", n + 1, f"import {b}")
        for n, (a, b) in enumerate(steps)
    )


def _indirect(*chains: tuple[Import, ...]) -> Report:
    problem = replace(
        _problem("forbidden", ("api", "db")),
        count=len(chains),
        imports=tuple(c[0] for c in chains),
        chains=chains,
    )
    return Report("app", ("api", "db"), (problem,), ())


LONG = _chain(("app.api.x", "app.billing"), ("app.billing", "app.store"), ("app.store", "app.db"))
SHORT = _chain(("app.api.y", "app.store"), ("app.store", "app.db"))


def test_a_chain_is_drawn_step_by_step():
    text = report_to_text(_indirect(LONG))

    assert text.startswith(
        "FORBIDDEN api -> db (indirect, 1 import leads there) forbidden by [archview.forbidden]\n"
        "  app/api/x.py:1  import app.billing\n"
        "    app/billing.py:2  import app.store\n"
        "      app/store.py:3  import app.db\n"
        "  hint: "
    )


def test_only_the_first_chain_is_drawn_and_the_rest_are_counted():
    text = report_to_text(_indirect(SHORT, LONG, LONG))

    assert "(indirect, 3 imports lead there)" in text
    assert "app/billing.py" not in text
    assert "  ... and 2 more imports lead there (--format json lists all)\n" in text
    assert "1 more import leads there (" in report_to_text(_indirect(SHORT, LONG))


def test_the_json_gives_the_chain_each_import_starts():
    [problem] = report_to_dict(_indirect(SHORT, LONG))["problems"]

    assert [[step["imported"] for step in c] for c in problem["chains"]] == [
        ["app.store", "app.db"],
        ["app.billing", "app.store", "app.db"],
    ]
    assert [c[0] for c in problem["chains"]] == problem["imports"]


def test_a_problem_with_direct_imports_has_no_chains_key():
    report = Report("proj", ("a", "b"), (_problem("forbidden", ("a", "b")),), ())

    assert "chains" not in report_to_dict(report)["problems"][0]


def test_a_zone_problem_names_the_zone():
    measured = metrics(ca=5, ce=0, abstractions=0, definitions=1)
    report = Report("proj", ("a",), (_problem("zone", ("a",)),), (), {"a": measured})

    assert "ZONE a is in the zone of pain" in report_to_text(report)


def test_names_are_listed_the_way_a_sentence_lists_them():
    assert and_join(["a"]) == "a"
    assert and_join(["a", "b"]) == "a and b"
    assert and_join(["a", "b", "c"]) == "a, b, and c"
