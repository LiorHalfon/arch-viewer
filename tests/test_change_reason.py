"""Each component's one reason to change, and the why it gives a broken rule (C22, ADR 0031).

A component, or a package outside the project, may say what makes it change in
`[archview.change_reason]`. When a rule breaks, `check` puts the two ends' reasons side
by side, so the agent sees what the import would tie together.
"""

import shutil
import textwrap
from pathlib import Path

import pytest

from archview.model.graph import Import, Model, Node
from archview.render.check import report_to_dict, report_to_text
from archview.rules.baseline import apply_baseline, baseline_of
from archview.rules.check import check
from archview.rules.config import Config, ConfigError, Forbidden
from archview.rules.report import Notice
from archview.rules.rules_file import parse_config, parse_nested_config
from archview.rules.why import reason_of
from archview.workspace import check_workspace, open_workspace
from tests.builders import model, model_with_external

# The rules file


def test_reads_one_reason_to_change_per_component_or_package():
    config = parse_config(
        {
            "change_reason": {
                "orders": "the business changes",
                "sqlalchemy": "we replace the database library",
            }
        }
    )

    assert config.change_reason == {
        "orders": "the business changes",
        "sqlalchemy": "we replace the database library",
    }


def test_no_table_means_no_reasons():
    assert parse_config({}).change_reason == {}


def test_a_list_is_rejected_as_more_than_one_reason():
    with pytest.raises(
        ConfigError, match=r"\[archview.change_reason\] orders: one reason to change, not a list"
    ):
        parse_config({"change_reason": {"orders": ["a", "b"]}})


@pytest.mark.parametrize("value", ["", "  ", 3])
def test_a_reason_must_be_a_sentence(value):
    with pytest.raises(
        ConfigError,
        match=r"\[archview.change_reason\] orders must be a sentence: what makes orders change",
    ):
        parse_config({"change_reason": {"orders": value}})


def test_an_unquoted_dotted_key_is_told_to_use_quotes():
    # TOML reads `kitchen.stations = "..."` as a table `kitchen` holding `stations`.
    with pytest.raises(
        ConfigError,
        match=r"\[archview.change_reason\] kitchen.stations: write a dotted name in quotes, "
        r'"kitchen.stations" = "\.\.\.", or TOML reads it as a table',
    ):
        parse_config({"change_reason": {"kitchen": {"stations": "x"}}})


def test_the_table_must_be_a_table():
    with pytest.raises(
        ConfigError,
        match=r'\[archview.change_reason\] must be a table: component = "its one reason to change"',
    ):
        parse_config({"change_reason": "x"})


def test_a_nested_file_and_the_workspace_take_reasons_too():
    nested = parse_nested_config(
        {"change_reason": {"oven": "the oven changes"}}, Config(), "shop/k/archview.toml", "shop.k"
    )
    assert nested.change_reason == {"oven": "the oven changes"}

    ws = parse_config(
        {"workspace": {"packages": ["core"], "change_reason": {"core": "the rules change"}}}
    )
    assert ws.workspace.change_reason == {"core": "the rules change"}


def test_the_old_reasons_table_is_gone():
    with pytest.raises(ConfigError, match=r"unknown key 'reasons'"):
        parse_config({"reasons": {}})
    with pytest.raises(ConfigError, match=r"unknown key 'reason'"):
        parse_config({"forbidden": [{"from": "a", "to": "b", "reason": "x"}]})


# The check

DOMAIN_TO_INFRA = model(("app.domain.order", "app.infra.db"))
BOTH = {"domain": "the business changes", "infra": "we change the database"}
WHY = (
    "domain changes when the business changes.\n"
    "infra changes when we change the database.\n"
    "With this import, domain may have to change when we change the database."
)


def problem(report):
    [found] = report.problems
    return found


def broken(change_reason):
    config = Config(allowed={"domain": (), "infra": ()}, change_reason=change_reason)
    return check(DOMAIN_TO_INFRA, config)


def test_a_broken_rule_gets_both_ends_reasons_and_the_consequence():
    assert problem(broken(BOTH)).reason == WHY


def test_only_the_importer_described_gives_its_line_alone():
    reason = problem(broken({"domain": "the business changes"})).reason

    assert reason == "domain changes when the business changes."


def test_only_the_imported_described_gives_its_line_and_the_consequence():
    reason = problem(broken({"infra": "we change the database"})).reason

    assert reason == (
        "infra changes when we change the database.\n"
        "With this import, domain may have to change when we change the database."
    )


def test_nothing_described_gives_none():
    assert problem(broken({})).reason is None


def test_a_reason_written_with_when_and_a_full_stop_reads_once():
    written = {"domain": "When the business changes.", "infra": "when we change the database."}

    assert problem(broken(written)).reason == WHY


def test_a_reason_written_across_lines_reads_as_one_sentence():
    written = {"domain": "when the business\n    changes", "infra": "we change\nthe database"}

    assert problem(broken(written)).reason == WHY


def test_a_reason_ending_in_a_question_mark_gets_no_full_stop():
    reason = problem(broken({"infra": "we change the database?"})).reason

    assert reason == (
        "infra changes when we change the database?\n"
        "With this import, domain may have to change when we change the database?"
    )


def test_a_forbidden_rule_is_explained_the_same_way():
    config = Config(forbidden=(Forbidden("domain", "infra"),), change_reason=BOTH)

    found = problem(check(DOMAIN_TO_INFRA, config))
    assert (found.kind, found.reason) == ("forbidden", WHY)


def test_a_part_falls_back_to_its_owners_reason():
    m = model(("app.api.routes", "app.domain.order"), ("app.api.routes", "app.domain.money"))
    config = Config(
        allowed={"api": ("domain.money",), "domain": ()},
        change_reason={"domain": "the business changes"},
    )

    found = problem(check(m, config))
    assert found.components == ("api", "domain.order")
    assert found.reason == (
        "domain.order changes when the business changes.\n"
        "With this import, api may have to change when the business changes."
    )


def test_an_outside_package_explains_its_side():
    config = Config(
        externals={"llm": ()}, change_reason={"openai": "the model vendor changes its API"}
    )

    found = problem(check(model_with_external(), config))
    assert (found.kind, found.reason) == (
        "outside",
        "openai changes when the model vendor changes its API.\n"
        "With this import, llm may have to change when the model vendor changes its API.",
    )


def test_an_outside_package_with_a_dot_never_borrows_a_components_reason():
    # `chart.js` is an npm package, not a part of the component `chart`.
    m = Model(
        project="shop",
        nodes=(
            Node("shop", None, "package"),
            Node("shop.chart", "shop", "module", "shop/chart.py"),
            Node("shop.widgets", "shop", "module", "shop/widgets.py"),
            Node("chart.js", None, "external"),
        ),
        imports=(Import("shop.widgets", "chart.js", "shop/widgets.py", 1, "import chart.js"),),
    )
    config = Config(
        externals={"widgets": ()}, change_reason={"chart": "we change how dashboards draw"}
    )

    found = problem(check(m, config))
    assert (found.kind, found.reason) == ("outside", None)


def test_a_component_with_a_dot_never_borrows_another_components_reason():
    assert reason_of({"i18n": "the strings change"}, "i18n.ts", whole={"i18n", "i18n.ts"}) is None
    assert reason_of({"i18n": "the strings change"}, "i18n.lang", whole={"i18n"}) == (
        "the strings change"
    )


def test_a_cycle_lists_each_members_reason():
    m = model(("app.a.x", "app.b.y"), ("app.b.y", "app.a.x"))
    config = Config(change_reason={"a": "A changes", "b": "B changes"})

    [cycle] = [p for p in check(m, config).problems if p.kind == "cycle"]
    assert cycle.reason == "a changes when A changes.\nb changes when B changes."


def test_a_file_with_reasons_lists_the_components_without_one():
    warnings = broken({"domain": "when the business changes"}).warnings

    assert Notice("no_change_reason", "1 of 2 components has no change_reason: infra") in warnings


def test_the_notice_says_have_for_several():
    m = model(("app.a.x", "app.b.y"), ("app.b.y", "app.c.z"))
    warnings = check(m, Config(change_reason={"a": "A changes"})).warnings

    assert Notice("no_change_reason", "2 of 3 components have no change_reason: b, c") in warnings


def test_no_notice_without_the_table_or_once_every_component_has_one():
    for change_reason in ({}, BOTH):
        kinds = [w.kind for w in broken(change_reason).warnings]
        assert "no_change_reason" not in kinds


def nothing_named(name):
    return Notice(
        "unknown_component",
        f"[archview.change_reason] names {name!r}, which is no component here and no "
        "package imported from outside",
    )


def test_a_key_that_names_nothing_is_a_warning():
    assert nothing_named("domian") in broken({**BOTH, "domian": "x"}).warnings


def test_a_dotted_key_that_places_nowhere_is_a_warning():
    warnings = broken({**BOTH, "domian.order": "x", "domain.ordr": "y"}).warnings

    assert nothing_named("domian.order") in warnings
    assert nothing_named("domain.ordr") in warnings


def test_a_part_one_level_down_is_no_typo():
    kinds = [w.kind for w in broken({**BOTH, "domain.order": "x"}).warnings]

    assert "unknown_component" not in kinds


def test_a_part_too_deep_for_any_problem_here_is_a_warning():
    # The key someone writes in the root file to explain a nested scope's break.
    m = model(
        ("app.kitchen.stations.boxing", "app.kitchen.stations.dough"),
        ("app.front.menu", "app.kitchen.tickets"),
    )
    config = Config(change_reason={"kitchen.stations.boxing": "x"})

    assert (
        Notice(
            "unknown_component",
            "[archview.change_reason] names 'kitchen.stations.boxing', which no problem here "
            "can name: a part shows as its component and one part below it "
            "('kitchen.stations'); explain what lies deeper in a rules file closer to it",
        )
        in check(m, config).warnings
    )


def test_a_key_for_an_imported_outside_package_is_no_typo():
    config = Config(externals={"llm": ()}, change_reason={"openai": "the vendor changes"})

    kinds = [w.kind for w in check(model_with_external(), config).warnings]
    assert "unknown_component" not in kinds


# The report


def test_the_text_report_puts_why_before_the_hint():
    lines = report_to_text(broken(BOTH)).splitlines()

    i = lines.index("  why: domain changes when the business changes.")
    assert lines[i + 1] == "       infra changes when we change the database."
    assert lines[i + 2] == (
        "       With this import, domain may have to change when we change the database."
    )
    assert lines[i + 3].startswith("  hint: ")


def test_the_text_report_has_no_why_without_reasons():
    assert "why:" not in report_to_text(broken({}))


def test_the_json_report_gives_the_why_as_reason():
    [found] = report_to_dict(broken(BOTH))["problems"]

    assert found["reason"] == WHY
    assert list(found).index("reason") == list(found).index("hint") - 1


def test_a_baselined_problem_stays_one_line():
    report = broken(BOTH)

    text = report_to_text(apply_baseline(report, baseline_of(report), "baseline.json"))

    assert "why:" not in text


# Between the packages of a workspace

FIXTURE = Path(__file__).parent / "fixtures" / "workspace"


def test_a_workspace_key_that_names_no_package_or_component_is_a_warning(tmp_path):
    shutil.copytree(FIXTURE, tmp_path, dirs_exist_ok=True)
    (tmp_path / "archview.toml").write_text(
        textwrap.dedent(
            """
            [archview.workspace]
            packages = ["core", "plugin"]

            [archview.workspace.change_reason]
            core = "the story rules change"
            plugin = "a plugin's host changes"
            "core.model" = "the story model changes"
            "core.modle" = "x"
            nope = "y"
            """
        )
    )

    warnings = check_workspace(open_workspace(tmp_path)).between.warnings
    stray = sorted(w.message for w in warnings if w.kind == "unknown_component")
    assert stray == [
        f"[archview.workspace.change_reason] names {name!r}, which is no package of the "
        "workspace or component of one"
        for name in ("core.modle", "nope")
    ]


def test_the_workspace_names_the_packages_without_a_reason(tmp_path):
    shutil.copytree(FIXTURE, tmp_path, dirs_exist_ok=True)
    (tmp_path / "archview.toml").write_text(
        '[archview.workspace]\npackages = ["core", "plugin"]\n\n'
        '[archview.workspace.change_reason]\nplugin = "a plugin\'s host changes"\n'
    )

    warnings = check_workspace(open_workspace(tmp_path)).between.warnings

    assert Notice("no_change_reason", "1 of 2 packages has no change_reason: core") in warnings


def test_between_packages_the_workspace_table_explains(tmp_path):
    shutil.copytree(FIXTURE, tmp_path, dirs_exist_ok=True)
    (tmp_path / "archview.toml").write_text(
        textwrap.dedent(
            """
            [archview.workspace]
            packages = ["core", "plugin"]

            [archview.workspace.allowed]
            core = []
            plugin = []

            [archview.workspace.change_reason]
            plugin = "a plugin's host changes"
            core = "the story rules change"
            """
        )
    )

    [found] = [p for p in check_workspace(open_workspace(tmp_path)).between.problems]
    assert found.components == ("plugin", "core")
    assert found.reason == (
        "plugin changes when a plugin's host changes.\n"
        "core changes when the story rules change.\n"
        "With this import, plugin may have to change when the story rules change."
    )
