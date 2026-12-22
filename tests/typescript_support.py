"""The TypeScript tests need Node, and the fixture needs `npm ci`; the viewer's JavaScript
tests and its CRAP score need `npm ci` at the root. Without them the tests skip - unless
ARCHVIEW_REQUIRE_TS is set (CI), where a missing setup is an error."""

import os
import shutil
from pathlib import Path

import pytest

TS_SAMPLE = Path(__file__).parent / "fixtures" / "ts-sample"
HAS_NODE = shutil.which("node") is not None
READY = HAS_NODE and (TS_SAMPLE / "node_modules" / "typescript").is_dir()
PACKAGES = Path(__file__).parent.parent / "node_modules"
NEEDED = ("eslint", "jsdom", "typescript")  # the root package.json's dev dependencies
HAS_PACKAGES = HAS_NODE and all((PACKAGES / name).is_dir() for name in NEEDED)

if os.environ.get("ARCHVIEW_REQUIRE_TS") and not (READY and HAS_PACKAGES):
    raise RuntimeError(
        "ARCHVIEW_REQUIRE_TS is set but node or a node_modules is missing; "
        "run npm ci and npm ci --prefix tests/fixtures/ts-sample"
    )

requires_node = pytest.mark.skipif(not HAS_NODE, reason="node is not installed")
requires_node_packages = pytest.mark.skipif(not HAS_PACKAGES, reason="run npm ci")
requires_typescript = pytest.mark.skipif(
    not READY, reason="run npm ci --prefix tests/fixtures/ts-sample"
)
