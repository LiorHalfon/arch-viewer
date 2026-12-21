"""The viewer's JavaScript modules have Node tests in tests/ui, and tsc checks them against the
server's types (ADR 0043); this runs both with pytest."""

import json
import re
import subprocess
from pathlib import Path

from archview.server.snapshot import answers
from archview.server.state import ViewerState
from tests.test_golden import check
from tests.typescript_support import requires_node_packages

REPO = Path(__file__).parent.parent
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
def test_the_viewer_type_checks():
    tsc = REPO / "node_modules" / ".bin" / "tsc"
    result = subprocess.run(
        [str(tsc), "-p", "jsconfig.json"], cwd=REPO, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stdout + result.stderr


# A finding is fixed in the code or in the types, as with ESLint (ADR 0028), so no comment
# may switch the check off for a line or a file.
SWITCHES = re.compile(r"@ts-(ignore|expect-error|nocheck)")


def test_no_comment_switches_the_type_check_off():
    checked = [
        *(REPO / "src" / "archview" / "ui").rglob("*.js"),
        *(REPO / "tests" / "ui").glob("*.js"),
    ]
    found = [
        f"{path.relative_to(REPO)}:{n}"
        for path in checked
        if "vendor" not in path.parts
        for n, line in enumerate(path.read_text().splitlines(), 1)
        if SWITCHES.search(line)
    ]
    assert found == []
