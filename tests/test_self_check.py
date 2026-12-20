"""The tool passes its own checker (requirement N8). Stands in for CI until there is one."""

from pathlib import Path

from archview.project import open_project, project_report
from archview.render.check import report_to_text

REPO = Path(__file__).parent.parent


def test_archview_passes_its_own_rules():
    project = open_project(REPO)
    report = project_report(project)

    assert project.config_path == REPO / "archview.toml"
    assert not report.failed, report_to_text(report)
    assert report.warnings == ()


def test_the_rules_package_holds_its_modules_to_rules_of_their_own():
    """A rules file inside `rules` (ADR 0039): every module declared, each with its one
    reason to change, so nothing in the file is out of date."""
    ((shown, report),) = project_report(open_project(REPO)).scopes

    assert shown == "src/archview/rules/archview.toml"
    assert "problems" in report.components
    assert not report.failed, report_to_text(report)
    assert report.warnings == ()
