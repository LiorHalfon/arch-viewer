"""The package passes its own archview.toml, as tests/test_self_check.py does for archview."""

from pathlib import Path

from archview.project import open_project
from archview.render.check import report_to_text
from archview.rules.check import check

HERE = Path(__file__).parent.parent


def test_the_hosted_viewer_passes_its_own_rules():
    project = open_project(HERE)
    report = check(project.model, project.config)

    assert project.config_path == HERE / "archview.toml"
    assert not report.failed, report_to_text(report)
    assert report.warnings == ()
