"""`pytest --cov` measures the viewer's JavaScript too: every Node process the tests start
writes what it ran to .coverage-js, where scripts/crap.py reads it (ADR 0040)."""

import os
import shutil

import pytest


def pytest_configure(config: pytest.Config) -> None:
    if config.getoption("cov_source", default=None) and "NODE_V8_COVERAGE" not in os.environ:
        folder = config.rootpath / ".coverage-js"
        shutil.rmtree(folder, ignore_errors=True)
        os.environ["NODE_V8_COVERAGE"] = str(folder)
