import gzip
import html
import io
import json
import logging
import tarfile
import tempfile
from collections.abc import Iterator
from urllib.parse import unquote

import httpx2
import pytest

from archkeep_hosted import draw as draw_module
from archkeep_hosted.draw import Drawer
from archkeep_hosted.github import GitHub
from archkeep_hosted.names import Ask, Repo
from archkeep_hosted.outcomes import NoMap
from archkeep_hosted.pages import Pages
from archkeep_hosted.store import FORMAT, Store

REPO = Repo("o", "r")
SHA = "a" * 40
SHA2 = "b" * 40
PACKAGE = {"r/__init__.py": "", "r/a.py": "import r.b\n", "r/b.py": ""}


def archive(files: dict[str, str]) -> bytes:
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as tar:
        for name, text in files.items():
            data = text.encode()
            info = tarfile.TarInfo(f"x-sha/{name}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return out.getvalue()


class Body(httpx2.SyncByteStream):
    def __init__(self, data: bytes, size: int = 64):
        self.chunks = [data[start : start + size] for start in range(0, len(data), size)]

    def __iter__(self) -> Iterator[bytes]:
        yield from self.chunks


class Site:
    """A fake GitHub: what it says about the repo, and every request it gets."""

    def __init__(self, files: dict[str, str] | None = None, language: str | None = "Python"):
        self.files = PACKAGE if files is None else files
        self.language = language
        self.commit = SHA
        self.full_name = "o/r"
        self.repo_status = 200
        self.archive_status = 200
        self.requests: list[str] = []

    @property
    def downloads(self) -> int:
        return sum("codeload" in url for url in self.requests)

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(str(request.url))
        path = request.url.path
        if request.url.host == "codeload.github.com":
            return httpx2.Response(self.archive_status, stream=Body(archive(self.files)))
        if path.startswith("/repos/") and "/commits/" in path:
            return httpx2.Response(200, text=self.commit)
        if path.startswith("/repos/"):
            if self.repo_status != 200:
                return httpx2.Response(self.repo_status)
            data = {
                "full_name": self.full_name,
                "default_branch": "main",
                "private": False,
                "language": self.language,
            }
            return httpx2.Response(200, json=data)
        return httpx2.Response(404)


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        self.now += 1
        return self.now


@pytest.fixture(autouse=True)
def scratch(tmp_path, monkeypatch):
    """Where unpack and bake make their folders, so that a test can see none is left."""
    folder = tmp_path / "tmp"
    folder.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(folder))
    return folder


@pytest.fixture
def site():
    return Site()


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "store", clock=lambda: 500.0)


def make(site, store, blocked=frozenset(), **options) -> Drawer:
    client = httpx2.Client(transport=httpx2.MockTransport(site))
    return Drawer(
        GitHub(client=client),
        store,
        blocked=blocked,
        about=lambda repo: f"about {repo}",
        **options,
    )


def run(drawer, repo=REPO, package=None):
    said: list[tuple[str, int | None]] = []
    saved = drawer(Ask(repo, package), lambda step, count: said.append((step, count)))
    return saved, said


def spy(store, monkeypatch) -> list:
    calls: list = []
    real = store.count

    def count(repo, outcome):
        calls.append((repo, outcome))
        real(repo, outcome)

    monkeypatch.setattr(store, "count", count)
    return calls


def test_a_new_repo_is_drawn_saved_and_said_in_order(site, store, scratch, monkeypatch):
    calls = spy(store, monkeypatch)
    saved, said = run(make(site, store))
    assert said == [("found", None), ("downloaded", 3), ("drawing", 3)]
    assert (saved.repo, saved.package, saved.commit) == (REPO, "r", SHA)
    assert (saved.boxes, saved.dependencies, saved.packages) == (2, 1, ("r",))
    assert saved.format == FORMAT
    assert saved.archkeep == draw_module.archkeep_version()
    assert saved.made == saved.checked > 0
    assert store.find(Ask(REPO, None)) == saved
    data = json.loads(gzip.decompress(store.path(saved).read_bytes()))
    assert data["about"] == "about o/r"
    assert calls == [(REPO, "map")]
    assert not list(scratch.iterdir())


def test_a_package_that_was_asked_for_is_not_the_default(site, store):
    site.files = PACKAGE | {"s/__init__.py": "", "s/a.py": ""}
    run(make(site, store), package="s")
    assert store.find(Ask(REPO, None)).package == "s"  # the first one saved is the default
    run(make(site, store), package="r")
    assert store.find(Ask(REPO, None)).package == "s"
    assert store.find(Ask(REPO, "r")).package == "r"


def test_the_same_commit_downloads_nothing_and_moves_checked_on(site, store, monkeypatch):
    first, _ = run(make(site, store))
    calls = spy(store, monkeypatch)
    again, said = run(make(site, store))
    assert site.downloads == 1
    assert again.made == first.made
    assert again.checked == 500.0
    assert store.find(Ask(REPO, None)).checked == 500.0
    assert said == [("found", None)]
    assert calls == [(REPO, "map")]


def test_a_new_commit_makes_a_new_map(site, store):
    run(make(site, store))
    site.commit = SHA2
    saved, _ = run(make(site, store))
    assert site.downloads == 2
    assert store.find(Ask(REPO, None)).commit == SHA2 == saved.commit


def test_another_archkeep_version_makes_a_new_map(site, store, monkeypatch):
    run(make(site, store))
    monkeypatch.setattr(draw_module, "archkeep_version", lambda: "99.0")
    saved, _ = run(make(site, store))
    assert site.downloads == 2
    assert saved.archkeep == "99.0"


def test_a_repo_that_became_private_loses_its_maps_and_its_name_is_not_logged(
    site, store, caplog, monkeypatch
):
    secret = Repo("owner-secret", "name-secret")
    site.full_name = "owner-secret/name-secret"
    drawer = make(site, store)
    run(drawer, secret)
    calls = spy(store, monkeypatch)
    site.repo_status = 404
    with (
        caplog.at_level(logging.INFO, logger="archkeep_hosted.draw"),
        pytest.raises(NoMap) as raised,
    ):
        run(drawer, secret)
    assert raised.value.case == "not_found"
    assert store.find(Ask(secret, None)) is None
    assert calls == [(None, "not_found")]
    assert [record.getMessage() for record in caplog.records] == ["-: not_found"]
    assert "secret" not in caplog.text


def test_a_failure_while_remaking_leaves_the_old_map(site, store, monkeypatch):
    old, _ = run(make(site, store))
    site.commit = SHA2
    site.archive_status = 500
    calls = spy(store, monkeypatch)
    with pytest.raises(NoMap) as raised:
        run(make(site, store))
    assert raised.value.case == "github"
    assert store.find(Ask(REPO, None)) == old
    assert calls == [(REPO, "github")]


def test_another_exception_is_counted_failed_and_raised(site, store, monkeypatch, scratch):
    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(draw_module, "bake", boom)
    calls = spy(store, monkeypatch)
    with pytest.raises(NoMap) as raised:
        run(make(site, store))
    assert raised.value.case == "failed"
    assert isinstance(raised.value.__cause__, RuntimeError)
    assert calls == [(REPO, "failed")]
    assert store.find(Ask(REPO, None)) is None
    assert not list(scratch.iterdir())


def test_a_failed_bake_carries_the_commit_into_the_report_link(site, store, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(draw_module, "bake", boom)
    with pytest.raises(NoMap) as raised:
        run(make(site, store))
    assert raised.value.commit == SHA
    page = Pages("https://maps.example", ()).no_map(REPO, raised.value)
    assert unquote(html.unescape(page)).count(SHA) == 1


def test_a_no_map_from_the_bake_without_a_commit_gets_the_repos(site, store, monkeypatch):
    def refuse(*args, **kwargs):
        raise NoMap("failed")

    monkeypatch.setattr(draw_module, "bake", refuse)
    with pytest.raises(NoMap) as raised:
        run(make(site, store))
    assert raised.value.commit == SHA


@pytest.mark.parametrize("asked", [Repo("O", "R"), Repo("o", "r")])
def test_a_blocked_name_in_any_letter_case_gets_nothing_downloaded(
    site, store, caplog, monkeypatch, asked
):
    calls = spy(store, monkeypatch)
    with (
        caplog.at_level(logging.INFO, logger="archkeep_hosted.draw"),
        pytest.raises(NoMap) as raised,
    ):
        run(make(site, store, blocked=frozenset({"o/r"})), asked)
    assert raised.value.case == "blocked"
    assert site.downloads == 0
    assert calls == [(None, "blocked")]
    assert [record.getMessage() for record in caplog.records] == ["-: blocked"]


def test_a_repo_renamed_from_a_blocked_name_is_blocked(site, store):
    site.full_name = "o/r"
    with pytest.raises(NoMap) as raised:
        run(make(site, store, blocked=frozenset({"o/r"})), Repo("new", "name"))
    assert raised.value.case == "blocked"
    assert site.downloads == 0


def test_a_renamed_repo_keeps_its_map_under_the_new_name(site, store):
    site.full_name = "old/name"
    run(make(site, store), Repo("old", "name"))
    site.full_name = "new/name"
    saved, _ = run(make(site, store), Repo("old", "name"))
    assert site.downloads == 1
    assert saved.repo == Repo("new", "name")
    assert store.find(Ask(Repo("new", "name"), None)) == saved
    assert store.find(Ask(Repo("old", "name"), None)) is None


def test_the_first_visit_by_an_old_name_remembers_the_new_one(site, store):
    site.full_name = "new/name"
    old, new = Repo("old", "name"), Repo("new", "name")
    while_drawing = []

    def say(step, files):
        while_drawing.append(store.moved(old))

    make(site, store)(Ask(old, None), say)

    assert set(while_drawing) == {None}  # until there is a map, a reload joins the same job
    assert store.moved(old) == new


def test_a_renamed_repo_with_no_map_is_not_remembered(site, store):
    site.full_name = "new/name"
    site.files, site.language = {"main.go": "package main"}, "Go"
    with pytest.raises(NoMap):
        run(make(site, store), Repo("old", "name"))
    assert store.moved(Repo("old", "name")) is None


def test_a_go_repo_is_language(site, store, caplog):
    site.files, site.language = {"main.go": "package main"}, "Go"
    with (
        caplog.at_level(logging.INFO, logger="archkeep_hosted.draw"),
        pytest.raises(NoMap) as raised,
    ):
        run(make(site, store))
    assert (raised.value.case, raised.value.language) == ("language", "Go")
    assert [record.getMessage() for record in caplog.records] == ["o/r: language"]


@pytest.mark.parametrize("language", ["TypeScript", "JavaScript"])
def test_a_script_repo_is_typescript(site, store, language):
    site.files, site.language = {"index.ts": ""}, language
    with pytest.raises(NoMap) as raised:
        run(make(site, store))
    assert raised.value.case == "typescript"


def test_a_typescript_repo_holding_a_python_package_is_drawn(site, store):
    site.language = "TypeScript"
    saved, _ = run(make(site, store))
    assert saved.package == "r"


@pytest.mark.parametrize("language", ["Python", None])
def test_a_repo_with_no_package_is_no_package(site, store, language):
    site.files, site.language = {"a.py": ""}, language
    with pytest.raises(NoMap) as raised:
        run(make(site, store))
    assert raised.value.case == "no_package"


def test_several_packages_and_no_ask_is_choose(site, store):
    site.files = {"p/__init__.py": "", "p/a.py": "", "q/__init__.py": "", "q/a.py": ""}
    with pytest.raises(NoMap) as raised:
        run(make(site, store))
    assert (raised.value.case, raised.value.packages) == ("choose", ("p", "q"))


def test_a_slow_download_past_the_deadline_is_github(site, store, scratch):
    with pytest.raises(NoMap) as raised:
        run(make(site, store, deadline=0.5, clock=Clock()))
    assert raised.value.case == "github"
    assert not list(scratch.iterdir())


def test_the_deadline_is_a_keyword_with_a_default_of_two_minutes(site, store):
    assert make(site, store)._deadline == 120.0


def test_a_github_failure_while_reading_facts_is_counted_without_a_name(site, store, monkeypatch):
    site.repo_status = 500
    calls = spy(store, monkeypatch)
    with pytest.raises(NoMap) as raised:
        run(make(site, store))
    assert raised.value.case == "github"
    assert calls == [(None, "github")]
