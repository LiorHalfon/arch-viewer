"""The viewer's JavaScript modules have Node tests in tests/ui, and tsc checks them against the
server's types (ADR 0043), the modules in jsconfig.strict.json in strict mode (ADR 0044); this
runs both with pytest."""

import json
import re
import subprocess
from pathlib import Path

import pytest

from archview.server.snapshot import answers
from archview.server.state import ViewerState
from tests.test_golden import check
from tests.typescript_support import requires_node_packages

REPO = Path(__file__).parent.parent
UI = REPO / "src" / "archview" / "ui"
ROOTS = ("shop", "shop.orders", "shop.orders.checkout")
SOURCES = ("cart", "receipt", "shipping")


def _asked_by_the_page_tests(key: str) -> bool:
    endpoint, _, query = key.partition("?")
    if endpoint == "source":
        return query in {f"module=shop.orders.checkout.{name}" for name in SOURCES}
    if endpoint in ("view", "tree", "export"):
        plain = query.removeprefix("format=dot&").removeprefix("format=mermaid&")
        with_externals = endpoint == "view" and plain == "externals=true&root=shop"
        return with_externals or plain in {f"root={root}" for root in ROOTS}
    return True


def test_the_page_tests_run_on_what_the_server_answers():
    baked = answers(ViewerState(REPO / "examples" / "shop"))
    asked = {key: answer for key, answer in baked.items() if _asked_by_the_page_tests(key)}
    lines = (f"  {json.dumps(key)}: {json.dumps(answer)}" for key, answer in asked.items())
    check("shop-answers.json", "{\n" + ",\n".join(lines) + "\n}\n")


@requires_node_packages
def test_the_ui_modules_pass_their_node_tests():
    result = subprocess.run(
        ["node", "--test", "tests/ui/**/*.test.mjs"],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


@requires_node_packages
@pytest.mark.parametrize("config", ["jsconfig.json", "jsconfig.strict.json"])
def test_the_viewer_type_checks(config: str):
    tsc = REPO / "node_modules" / ".bin" / "tsc"
    result = subprocess.run(
        [str(tsc), "-p", config], cwd=REPO, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stdout + result.stderr


# A finding is fixed in the code or in the types, as with ESLint (ADR 0028), so no comment
# may switch the check off for a line or a file.
SWITCHES = re.compile(r"@ts-(ignore|expect-error|nocheck)")


def _checked_js() -> list[Path]:
    paths = [
        *(REPO / "src" / "archview" / "ui").rglob("*.js"),
        *(REPO / "tests" / "ui").glob("*.js"),
    ]
    return [path for path in paths if "vendor" not in path.parts]


def test_no_comment_switches_the_type_check_off():
    found = [
        f"{path.relative_to(REPO)}:{n}"
        for path in _checked_js()
        for n, line in enumerate(path.read_text().splitlines(), 1)
        if SWITCHES.search(line)
    ]
    assert found == []


# Strict mode's noImplicitAny asks for a type wherever tsc cannot work one out; writing
# `any` there would answer it and check nothing (ADR 0044).
JSDOC = re.compile(r"/\*\*.*?\*/", re.DOTALL)
ANY_IN_BRACES = re.compile(r"\{[^{}]*\bany\b")
COMMENT = re.compile(r"/\*.*?\*/|//[^\n]*", re.DOTALL)


def test_no_type_is_any():
    found = [
        str(path.relative_to(REPO))
        for path in _checked_js()
        if any(ANY_IN_BRACES.search(block) for block in JSDOC.findall(path.read_text()))
    ]
    types = REPO / "src" / "archview" / "ui" / "types.d.ts"
    if re.search(r"\bany\b", COMMENT.sub("", types.read_text())):
        found.append(str(types.relative_to(REPO)))
    assert found == []


# `$` finds an element of the page, index.html, and its type says the element is there
# (state.js); an element the viewer draws itself may not be, and `$maybe` finds it.
LOOKUP = re.compile(r'(?<![\w$])\$\("([^"]+)"\)')


def test_every_element_dollar_finds_is_in_the_page():
    page = set(re.findall(r'\bid="([^"]+)"', (UI / "index.html").read_text()))
    missing = {
        f"{path.relative_to(REPO)}: {element}"
        for path in _checked_js()
        for element in LOOKUP.findall(path.read_text())
        if element not in page
    }
    assert missing == set()
