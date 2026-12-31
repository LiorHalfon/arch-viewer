"""The docs' examples of a rules file are ones archkeep reads (ADR 0052)."""

import re
import tomllib
from pathlib import Path

import pytest

from archkeep.rules.rules_file import TOP_KEYS, parse_config

DOCS = Path(__file__).parent.parent / "docs"
PAGES = sorted([*(DOCS / "guide").glob("*.md"), *(DOCS / "rules").glob("*.md")])
TABLES = [
    pytest.param(tables["archkeep"], id=f"{page.stem}-{number}")
    for page in PAGES
    for number, block in enumerate(re.findall(r"```toml\n(.*?)```", page.read_text(), re.DOTALL))
    if "archkeep" in (tables := tomllib.loads(block))
]


@pytest.mark.parametrize("table", TABLES)
def test_each_example_is_a_rules_file(table):
    parse_config(table)


def test_the_reference_shows_every_key():
    page = (DOCS / "rules" / "reference.md").read_text()
    missing = [key for key in TOP_KEYS if not re.search(rf"\b{key}\b", page)]

    assert missing == []
