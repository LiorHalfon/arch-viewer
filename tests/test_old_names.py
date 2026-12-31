"""Files from before the rename to archkeep are still read, and `check` says which ones to
rename (ADR 0049)."""

import json
import re
import shutil
import tomllib
from pathlib import Path

import pytest

from archkeep.cli import main
from archkeep.project import open_project, project_report

ROOT = Path(__file__).parents[1]
FIXTURES = Path(__file__).parent / "fixtures"
CHECKOUT = Path("shop/orders/checkout")


def renamed(path: Path) -> None:
    """The rules file at `path` as archview wrote it."""
    text = path.read_text().replace("archkeep", "archview")
    path.unlink()
    (path.parent / "archview.toml").write_text(text)


@pytest.fixture
def shop(tmp_path) -> Path:
    repo = tmp_path / "shop"
    shutil.copytree(ROOT / "examples" / "shop", repo)
    renamed(repo / "archkeep.toml")
    renamed(repo / CHECKOUT / "archkeep.toml")
    return repo


def old_name(report) -> list[str]:
    return [w.message for w in report.warnings if w.kind == "old_name"]


def test_old_rules_files_are_checked_and_named(shop):
    report = project_report(open_project(shop))
    ((shown, nested),) = report.scopes

    assert shown == "shop/orders/checkout/archview.toml"
    assert nested.failed
    assert any(p.rule == "archview.allowed.receipt" for p in nested.problems)
    (message,) = old_name(report)
    assert "rename archview.toml, shop/orders/checkout/archview.toml," in message


def test_new_names_give_no_warning():
    assert old_name(project_report(open_project(ROOT / "examples" / "shop"))) == []


def test_the_new_file_wins_where_a_folder_has_both(shop):
    (shop / CHECKOUT / "archkeep.toml").write_text("[archkeep]\nfail_on_cycles = false\n")

    ((shown, nested),) = project_report(open_project(shop)).scopes

    assert shown == "shop/orders/checkout/archkeep.toml"
    assert not nested.failed


def test_a_file_renamed_without_its_tables_still_works(shop):
    (shop / "archview.toml").rename(shop / "archkeep.toml")

    assert open_project(shop).config.table == "archview"


def test_an_old_table_in_pyproject_counts(shop):
    rules = (shop / "archview.toml").read_text()
    (shop / "archview.toml").unlink()
    tables = re.sub(r"(?m)^(\[+)archview", r"\1tool.archview", rules)
    (shop / "pyproject.toml").write_text(tables)

    assert open_project(shop).config.table == "tool.archview"


def test_an_old_baseline_is_read_and_updated_in_place(shop):
    assert main(["check", str(shop), "--update-baseline"]) == 0
    new, old = (shop / CHECKOUT / f"{name}-baseline.json" for name in ("archkeep", "archview"))
    data = json.loads(new.read_text())
    new.unlink()
    old.write_text(json.dumps({"archview_baseline": 1, "entries": data["entries"]}))

    assert main(["check", str(shop)]) == 0
    assert main(["check", str(shop), "--update-baseline"]) == 0
    assert not new.exists()
    assert json.loads(old.read_text()) == data


def test_init_for_a_package_sees_the_old_file(shop, capsys):
    assert main(["init", str(shop), "--root", "shop.orders.checkout"]) == 2
    assert "already has rules" in capsys.readouterr().err


def test_a_workspace_names_its_own_old_file(tmp_path, capsys):
    repo = tmp_path / "workspace"
    shutil.copytree(FIXTURES / "workspace", repo)
    renamed(repo / "archkeep.toml")

    main(["check", str(repo), "--format", "json"])

    warnings = json.loads(capsys.readouterr().out)["between"]["warnings"]
    assert [w["kind"] for w in warnings if w["kind"] == "old_name"] == ["old_name"]


def test_the_old_name_on_pypi_installs_archkeep_and_the_old_commands():
    project = tomllib.loads((ROOT / "compat/arch-viewer/pyproject.toml").read_text())["project"]
    ours = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]

    assert project["name"] == "arch-viewer"
    assert project["dependencies"] == ["archkeep>=0.12.0"]
    assert set(project["scripts"]) == {"archview", "arch-viewer"}
    assert set(project["scripts"].values()) == {ours["scripts"]["archkeep"]}
