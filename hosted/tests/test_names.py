import pytest

from archkeep_hosted.names import Repo, is_package_path, parse_repo, repo_from_text
from archkeep_hosted.outcomes import NoMap

UVICORN = Repo("encode", "uvicorn")


@pytest.mark.parametrize(
    "text",
    [
        "encode/uvicorn",
        " encode/uvicorn/ ",
        "github.com/encode/uvicorn",
        "https://github.com/encode/uvicorn/tree/master/uvicorn?tab=readme#install",
        "git@github.com:encode/uvicorn.git",
        "https://archkeep.dev/encode/uvicorn",
        "archkeep.dev/encode/uvicorn",
        "https://www.github.com/encode/uvicorn.git",
    ],
)
def test_repo_from_text(text):
    assert repo_from_text(text, "archkeep.dev") == UVICORN


@pytest.mark.parametrize(
    "text",
    [
        "",
        "uvicorn",
        "-/ui",
        "a/..",
        "a/.git",
        "a/b c",
        "<script>/x",
        "https://example.com/a/b",
        "example.com/a/b",
        "git@example.com:a/b.git",
        "a/b\nc",
        "a" * 40 + "/b",
        "https://[abc/x/y",
        "https://[x]/a/b",
        "https://github.com\u2100/a/b",
    ],
)
def test_refuses_what_github_could_not_name(text):
    assert repo_from_text(text, "archkeep.dev") is None


def test_the_own_host_comes_from_the_setting():
    assert repo_from_text("https://other.test/a/b", "other.test") == Repo("a", "b")
    assert repo_from_text("https://archkeep.dev/a/b", "other.test") is None


def test_a_repo_is_compared_without_its_case():
    repo = parse_repo("Encode", "UviCorn.git")

    assert repo is not None
    assert str(repo) == "Encode/UviCorn"
    assert repo.key == "encode/uvicorn"


def test_names_at_the_limits_of_the_rules():
    assert parse_repo("a" * 39, "b" * 100) is not None
    assert parse_repo("a" * 40, "b") is None
    assert parse_repo("a", "b" * 101) is None
    assert parse_repo("a", ".") is None


@pytest.mark.parametrize("text", ["uvicorn", "libs/core/langchain_core", "src/a-b/c.d", "x" * 300])
def test_package_paths(text):
    assert is_package_path(text)


@pytest.mark.parametrize(
    "text",
    ["", "/a", "a/", "a//b", ".git/x", "a/.hidden", "a/..", "x" * 301, "a\\b", "a/b\x00", "a\nb"],
)
def test_not_package_paths(text):
    assert not is_package_path(text)


def test_no_map_says_only_its_case():
    error = NoMap("language", language="Rust\nsecret", files=3, packages=("a",), commit="abc")

    assert str(error) == "language"
    assert (error.case, error.language, error.files, error.packages, error.commit) == (
        "language",
        "Rust\nsecret",
        3,
        ("a",),
        "abc",
    )
