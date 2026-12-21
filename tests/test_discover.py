"""Finding the top-level packages of a repo, so the CLI needs no configuration (V13)."""

from pathlib import Path

import pytest

from archview.extract.discover import find_named, find_packages, top_package

FIXTURES = Path(__file__).parent / "fixtures"


def make(root: Path, *files: str) -> Path:
    for name in files:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("")
    return root


def test_finds_a_package_that_sits_at_the_repo_root():
    assert find_packages(FIXTURES) == {"sample": FIXTURES}


def test_finds_packages_under_a_src_directory(tmp_path):
    make(tmp_path, "src/myapp/__init__.py", "src/myapp/core.py")

    assert find_packages(tmp_path) == {"myapp": tmp_path / "src"}


def test_treats_src_itself_as_the_package_when_it_has_an_init(tmp_path):
    make(tmp_path, "src/__init__.py", "src/webapp/__init__.py")

    assert find_packages(tmp_path) == {"src": tmp_path}


def test_skips_tests_and_build_directories(tmp_path):
    make(tmp_path, "myapp/__init__.py", "tests/__init__.py", "build/__init__.py")

    assert find_packages(tmp_path) == {"myapp": tmp_path}


def test_returns_nothing_for_a_repo_with_no_python_packages(tmp_path):
    make(tmp_path, "README.md", "web/index.html")

    assert find_packages(tmp_path) == {}


def test_prefers_the_src_copy_when_a_name_exists_in_both_places(tmp_path):
    make(tmp_path, "src/myapp/__init__.py", "myapp/__init__.py")

    assert find_packages(tmp_path) == {"myapp": tmp_path / "src"}


def test_a_folder_whose_name_has_a_dot_is_not_a_package(tmp_path):
    """No import statement can name `app.v1`, so grimp cannot find it either."""
    make(tmp_path, "app.v1/main.py")

    assert find_packages(tmp_path) == {}


def test_a_private_package_beside_a_public_one_is_not_found(tmp_path):
    """pytest's `_pytest` (ADR 0034): naming it finds it, guessing would ask which one."""
    make(tmp_path, "src/pytest/__init__.py", "src/_pytest/__init__.py")

    assert find_packages(tmp_path) == {"pytest": tmp_path / "src"}


@pytest.mark.parametrize("folder", ["src/_pytest", "_pytest", "tests"])
def test_a_package_the_search_skips_is_found_by_name(tmp_path, folder):
    make(tmp_path, "src/pytest/__init__.py", f"{folder}/__init__.py")
    path = tmp_path / folder

    assert find_named(tmp_path, path.name) == path.parent


@pytest.mark.parametrize("name", ["nope", "../other", "docs", "", "."])
def test_a_name_that_is_no_package_is_not_found(tmp_path, name):
    make(tmp_path / "repo", "app/__init__.py", "docs/index.md")
    make(tmp_path, "other/__init__.py")

    assert find_named(tmp_path / "repo", name) is None


def test_a_package_folder_is_its_own_top_package(tmp_path):
    make(tmp_path, "shop/__init__.py", "shop/orders/__init__.py")

    assert top_package(tmp_path / "shop") == tmp_path / "shop"


def test_a_folder_deep_inside_a_package_belongs_to_the_top_one(tmp_path):
    make(tmp_path, "shop/__init__.py", "shop/orders/__init__.py", "shop/orders/pay/__init__.py")

    assert top_package(tmp_path / "shop" / "orders" / "pay") == tmp_path / "shop"


def test_a_folder_without_an_init_is_not_in_a_package(tmp_path):
    make(tmp_path, "shop/__init__.py", "shop/static/logo.svg")

    assert top_package(tmp_path) is None
    assert top_package(tmp_path / "shop" / "static") is None


@pytest.mark.parametrize("marker", ["pyproject.toml", "setup.py", "setup.cfg", ".git"])
def test_a_project_folder_with_a_stray_init_is_not_a_package(tmp_path, marker):
    """Its code says `import app`, never `import repo.app`."""
    make(tmp_path, f"repo/{marker}", "repo/__init__.py", "repo/app/__init__.py")

    assert top_package(tmp_path / "repo") is None
    assert top_package(tmp_path / "repo" / "app") == tmp_path / "repo" / "app"


def test_a_folder_no_import_can_name_is_not_a_package(tmp_path):
    make(tmp_path, "my-repo/__init__.py", "my-repo/app/__init__.py")

    assert top_package(tmp_path / "my-repo") is None
    assert top_package(tmp_path / "my-repo" / "app") == tmp_path / "my-repo" / "app"


def test_a_folder_that_is_not_there_holds_no_packages(tmp_path):
    assert find_packages(tmp_path / "gone") == {}
