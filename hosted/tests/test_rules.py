"""The package passes its own archkeep.toml, as tests/test_self_check.py does for archkeep."""

from pathlib import Path

from archkeep.project import open_project
from archkeep.render.check import report_to_text
from archkeep.rules.check import check

HERE = Path(__file__).parent.parent


def test_the_hosted_viewer_passes_its_own_rules():
    project = open_project(HERE)
    report = check(project.model, project.config)

    assert project.config_path == HERE / "archkeep.toml"
    assert not report.failed, report_to_text(report)
    assert report.warnings == ()
