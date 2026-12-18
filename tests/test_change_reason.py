"""Each component's one reason to change, and the why it gives a broken rule (C22, ADR 0031).

A component, or a package outside the project, may say what makes it change in
`[archview.change_reason]`. When a rule breaks, `check` puts the two ends' reasons side
by side, so the agent sees what the import would tie together.
"""

import pytest

from archview.rules.config import Config, ConfigError, parse_config, parse_nested_config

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
