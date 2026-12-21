"""The scripts on the pages have Node tests in tests/site; this runs them with pytest.

They need Node and `npm ci` at the repo root (jsdom). Without them the tests skip, unless
HOSTED_REQUIRE_NODE is set (CI), where a missing setup is an error."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
HAS_NODE = shutil.which("node") is not None
READY = HAS_NODE and (ROOT / "node_modules" / "jsdom").is_dir()

if os.environ.get("HOSTED_REQUIRE_NODE") and not READY:
    raise RuntimeError(
        "HOSTED_REQUIRE_NODE is set but node or the root's node_modules is missing; "
        "run npm ci at the repo root"
    )


@pytest.mark.skipif(not READY, reason="needs node and npm ci at the repo root")
def test_the_site_scripts_pass_their_node_tests():
    result = subprocess.run(
        ["node", "--test", "hosted/tests/site/*.test.mjs"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
