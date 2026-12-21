from pathlib import Path

import pytest

from archview_hosted.outcomes import NoMap
from archview_hosted.packages import Found, choose, find


def touch(root: Path, *paths: str) -> None:
    for path in paths:
        file = root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("")


def test_finds_every_package_in_a_monorepo_most_files_first(tmp_path):
    touch(
        tmp_path,
        "libs/core/lc_core/__init__.py",
        "libs/core/lc_core/a.py",
        "libs/core/lc_core/b.py",
        "libs/cli/lc_cli/__init__.py",
    )

    assert find(tmp_path, mostly_python=True) == [
        Found("libs/core/lc_core", 3),
        Found("libs/cli/lc_cli", 1),
    ]


def test_ties_are_ordered_by_path(tmp_path):
    touch(tmp_path, "b/__init__.py", "a/__init__.py")

    assert [found.path for found in find(tmp_path, mostly_python=True)] == ["a", "b"]


def test_nothing_below_a_package_is_looked_at(tmp_path):
    touch(tmp_path, "pkg/__init__.py", "pkg/sub/__init__.py", "pkg/sub/deep/x.py")

    assert find(tmp_path, mostly_python=True) == [Found("pkg", 3)]


def test_a_stray_init_in_the_top_folder_changes_nothing(tmp_path):
    touch(tmp_path, "__init__.py", "pkg/__init__.py")

    assert find(tmp_path, mostly_python=True) == [Found("pkg", 1)]


@pytest.mark.parametrize(
    "folder",
    ["tests", "docs", ".github", "_vendor", "{{cookiecutter.name}}", "a/tests", "x/.hidden"],
)
def test_skipped_folders_hold_no_package(tmp_path, folder):
    touch(tmp_path, f"{folder}/pkg/__init__.py")

    assert find(tmp_path, mostly_python=True) == []


def test_a_private_folder_is_a_package_when_it_has_an_init_but_is_never_walked_into(tmp_path):
    touch(tmp_path, "src/_pytest/__init__.py", "src/_pytest/a.py", "_vendor/pkg/__init__.py")

    assert find(tmp_path, mostly_python=True) == [Found("src/_pytest", 2)]


def test_a_skipped_folder_below_a_package_still_counts_its_files(tmp_path):
    touch(tmp_path, "pkg/__init__.py", "pkg/tests/test_a.py")

    assert find(tmp_path, mostly_python=True) == [Found("pkg", 2)]


def test_a_template_name_is_skipped_with_everything_below(tmp_path):
    touch(tmp_path, "{{cookiecutter.slug}}/src/pkg/__init__.py")

    assert find(tmp_path, mostly_python=True) == []


def test_a_folder_that_cannot_be_imported_is_walked_like_any_other(tmp_path):
    touch(tmp_path, "my-project/__init__.py", "my-project/real/__init__.py", "class/__init__.py")

    assert find(tmp_path, mostly_python=True) == [Found("my-project/real", 1)]


def test_a_package_without_init_is_found_only_in_a_mostly_python_repo(tmp_path):
    touch(tmp_path, "app/main.py")

    assert find(tmp_path, mostly_python=True) == [Found("app", 1)]
    assert find(tmp_path, mostly_python=False) == []


def test_the_fallback_keeps_only_names_python_can_import(tmp_path):
    touch(tmp_path, "my-app/main.py")

    assert find(tmp_path, mostly_python=True) == []


def test_the_fallback_does_not_run_when_a_package_was_found(tmp_path):
    touch(tmp_path, "pkg/__init__.py", "app/main.py")

    assert find(tmp_path, mostly_python=True) == [Found("pkg", 1)]


def test_the_fallback_looks_in_src(tmp_path):
    touch(tmp_path, "src/app/main.py", "src/app/util.py")

    assert find(tmp_path, mostly_python=True) == [Found("src/app", 2)]


def test_loose_scripts_in_the_top_folder_are_no_package(tmp_path):
    touch(tmp_path, "__init__.py", "main.py", "helpers.py")

    assert find(tmp_path, mostly_python=True) == []
    assert find(tmp_path, mostly_python=False) == []


def test_deep_nesting_does_not_hit_the_recursion_limit(tmp_path):
    deep = "/".join(["d"] * 400)
    touch(tmp_path, f"{deep}/pkg/__init__.py")

    assert find(tmp_path, mostly_python=True) == [Found(f"{deep}/pkg", 1)]


def pkg(path: str, files: int = 2) -> Found:
    return Found(path, files)


def test_the_only_package_is_picked():
    assert choose([pkg("src/lib")], "anything", None) == pkg("src/lib")


def test_the_package_with_the_repos_name_is_picked_ignoring_case_and_dashes():
    found = [pkg("src/other", 9), pkg("src/My_Lib", 3), pkg("tools/my_lib", 2)]

    assert choose(found, "my-lib", None) == pkg("src/My_Lib", 3)


def test_leading_underscores_do_not_count_in_the_name_and_the_largest_match_wins():
    found = [pkg("src/_pytest", 70), pkg("src/pytest", 2)]

    assert choose(found, "pytest", None) == pkg("src/_pytest", 70)


def test_several_packages_and_no_match_ask_the_visitor():
    found = [pkg("a/one", 5), pkg("b/two", 3)]

    with pytest.raises(NoMap) as raised:
        choose(found, "repo", None)

    assert raised.value.case == "choose"
    assert raised.value.packages == ("a/one", "b/two")


def test_an_ask_picks_that_package():
    found = [pkg("a/one", 5), pkg("b/two", 3)]

    assert choose(found, "one", "b/two") == pkg("b/two", 3)


def test_an_ask_for_a_package_that_is_not_there_asks_again():
    with pytest.raises(NoMap) as raised:
        choose([pkg("a/one"), pkg("b/two")], "repo", "c/three")

    assert raised.value.case == "choose"
    assert raised.value.packages == ("a/one", "b/two")


def test_no_package_at_all():
    with pytest.raises(NoMap) as raised:
        choose([], "repo", None)

    assert raised.value.case == "no_package"


def test_a_package_of_one_file_has_no_map_and_names_the_others():
    found = [pkg("a/big", 5), pkg("b/tiny", 1)]

    with pytest.raises(NoMap) as raised:
        choose(found, "repo", "b/tiny")

    assert raised.value.case == "single_file"
    assert raised.value.packages == ("a/big",)


def test_the_only_package_being_one_file_is_a_single_file():
    with pytest.raises(NoMap) as raised:
        choose([pkg("tiny", 1)], "repo", None)

    assert raised.value.case == "single_file"
    assert raised.value.packages == ()


def test_the_package_picked_by_name_being_one_file_is_a_single_file():
    with pytest.raises(NoMap) as raised:
        choose([pkg("big", 5), pkg("repo", 1)], "repo", None)

    assert raised.value.case == "single_file"
    assert raised.value.packages == ("big",)
