import gzip
import json
import os
from pathlib import Path

import pytest

from archview_hosted.names import Ask, Repo
from archview_hosted.store import FORMAT, Saved, Store

REPO = Repo("Encode", "Uvicorn")


def saved(package: str = "uvicorn", repo: Repo = REPO, **changes: object) -> Saved:
    fields: dict[str, object] = {
        "repo": repo,
        "package": package,
        "commit": "a" * 40,
        "archview": "0.1",
        "format": FORMAT,
        "made": 1.0,
        "checked": 1.0,
        "boxes": 5,
        "dependencies": 7,
        "packages": ("uvicorn", "docs/x"),
    }
    return Saved(**(fields | changes))  # type: ignore[arg-type]


class Clock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        self.now += 1
        return self.now


@pytest.fixture
def store(tmp_path: Path) -> Store:
    return Store(tmp_path, clock=Clock())


def names(root: Path) -> list[str]:
    return sorted(str(path.relative_to(root)) for path in root.rglob("*"))


def test_put_then_find_in_any_case_and_default(tmp_path: Path, store: Store):
    store.put(saved(), gzip.compress(b"{}"), default=True)
    again = Store(tmp_path)
    for asked in (REPO, Repo("encode", "uvicorn"), Repo("ENCODE", "UVICORN")):
        found = again.find(Ask(asked, "UviCorn"))
        assert found == saved()
        assert again.find(Ask(asked, None)) == saved()
    assert again.path(saved()).read_bytes() == gzip.compress(b"{}")
    assert again.find(Ask(REPO, "other")) is None


def test_second_put_replaces_and_keeps_other_packages(store: Store):
    store.put(saved(), b"one", default=True)
    store.put(saved("docs/x"), b"two", default=False)
    store.put(saved(boxes=9), b"three", default=False)
    assert store.find(Ask(REPO, "uvicorn")) == saved(boxes=9)
    assert store.path(saved()).read_bytes() == b"three"
    assert store.find(Ask(REPO, "docs/x")) == saved("docs/x")
    assert store.path(saved("docs/x")).name == "docs%2Fx.json.gz"
    assert store.find(Ask(REPO, None)) == saved(boxes=9)


def test_default_moves_when_asked(store: Store):
    store.put(saved(), b"one", default=True)
    store.put(saved("docs/x"), b"two", default=True)
    found = store.find(Ask(REPO, None))
    assert found is not None
    assert found.package == "docs/x"


def test_limit_removes_the_repos_opened_longest_ago(tmp_path: Path):
    clock = Clock()
    store = Store(tmp_path, clock=clock)
    a, b, c = (Repo("o", name) for name in "abc")
    for repo in (a, b, c):
        store.put(saved(repo=repo), b"x" * 10, default=True)
    store.opened(c)
    store.opened(a)
    store = Store(tmp_path, limit=25, clock=clock)
    store.put(saved(repo=Repo("o", "d")), b"x" * 10, default=True)
    assert store.find(Ask(b, None)) is None
    assert store.find(Ask(c, None)) is None
    assert store.find(Ask(a, None)) is not None
    assert store.find(Ask(Repo("o", "d"), None)) is not None
    assert (tmp_path / "o" / "b" / "repo.json").exists()
    assert not list((tmp_path / "o" / "b").glob("*.json.gz"))


def test_limit_never_removes_the_repo_just_put(tmp_path: Path):
    store = Store(tmp_path, limit=5, clock=Clock())
    store.put(saved(), b"x" * 10, default=True)
    assert store.find(Ask(REPO, None)) is not None


def test_other_format_is_not_found_and_is_replaced(store: Store):
    store.put(saved(format=0), b"old", default=True)
    assert store.find(Ask(REPO, None)) is None
    store.put(saved(), b"new", default=True)
    assert store.find(Ask(REPO, None)) == saved()


def test_checked_keeps_the_time(tmp_path: Path, store: Store):
    store.put(saved(), b"x", default=True)
    now = store.checked(saved())
    assert now.checked > 1.0
    assert Store(tmp_path).find(Ask(REPO, None)) == now
    assert store.checked(saved("gone")).package == "gone"


def test_rename_to_another_name_and_back_in_case(tmp_path: Path, store: Store):
    store.put(saved(), b"x", default=True)
    store.opened(REPO)
    new = Repo("encode", "starlette")
    store.rename(REPO, new)
    assert store.find(Ask(REPO, None)) is None
    found = store.find(Ask(new, None))
    assert found is not None
    assert found.repo == new
    assert store.path(found).read_bytes() == b"x"
    assert not (tmp_path / "encode" / "uvicorn").exists()
    store.rename(new, Repo("ENCODE", "Starlette"))
    again = store.find(Ask(new, None))
    assert again is not None
    assert again.repo == Repo("ENCODE", "Starlette")
    store.rename(Repo("no", "such"), Repo("no", "one"))


class Fixed:
    def __init__(self, now: float) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


OLD, NEW = Repo("Old", "Name"), Repo("New", "Name")
DAY = 86_400


def test_an_old_name_is_remembered_for_a_day(tmp_path: Path):
    clock = Fixed(1_000.0)
    store = Store(tmp_path, clock=clock)
    store.point(OLD, NEW)

    assert store.moved(Repo("old", "NAME")) == NEW
    assert Store(tmp_path, clock=clock).moved(OLD) == NEW
    assert store.moved(NEW) is None
    clock.now += DAY
    assert store.moved(OLD) == NEW
    clock.now += 1  # someone may own the old name by now: ask GitHub again
    assert store.moved(OLD) is None


def test_a_changed_letter_case_is_not_a_move(tmp_path: Path, store: Store):
    store.point(REPO, Repo("ENCODE", "uvicorn"))
    assert store.moved(REPO) is None
    assert names(tmp_path) == []


def test_a_name_that_moves_back_makes_no_loop(store: Store):
    store.point(OLD, NEW)
    store.point(NEW, OLD)
    assert (store.moved(NEW), store.moved(OLD)) == (OLD, None)


def test_dropping_a_repo_removes_every_name_that_leads_to_it(tmp_path: Path, store: Store):
    """It may be private now, so its name must not stay on the disk."""
    oldest, other = Repo("Oldest", "Name"), Repo("Other", "Name")
    store.put(saved(repo=NEW), b"x", default=True)
    store.point(oldest, OLD)
    store.point(OLD, NEW)
    store.point(other, REPO)

    store.drop(NEW)

    assert (store.moved(oldest), store.moved(OLD)) == (None, None)
    assert store.moved(other) == REPO
    assert names(tmp_path) == ["other", "other/name", "other/name/moved.json"]


def test_an_old_name_past_its_day_is_deleted_at_the_next_move(tmp_path: Path):
    clock = Fixed(1_000.0)
    store = Store(tmp_path, clock=clock)
    store.point(OLD, NEW)
    clock.now += DAY + 1
    store.point(Repo("a", "b"), Repo("c", "d"))
    assert names(tmp_path) == ["a", "a/b", "a/b/moved.json"]


def test_a_map_saved_at_an_old_name_ends_the_move(store: Store):
    store.point(OLD, NEW)
    store.put(saved(repo=OLD), b"x", default=True)
    assert store.moved(OLD) is None


@pytest.mark.parametrize(
    "text",
    [
        "{",
        "[]",
        "{}",
        '{"owner": 1, "name": "x", "at": 100}',
        '{"owner": "new", "name": 1, "at": 100}',
        '{"owner": "new", "name": null, "at": 100}',
        '{"owner": "//evil.example", "name": "x", "at": 100}',
        '{"owner": "Old", "name": "name", "at": 100}',
        '{"owner": "new", "name": "x", "at": "100"}',
        '{"owner": "new", "name": "x", "at": 9e9}',
        '{"owner": "new", "name": "x", "at": 1' + "0" * 400 + "}",
    ],
)
def test_a_damaged_move_is_no_move(tmp_path: Path, store: Store, text: str):
    store.point(OLD, NEW)
    (tmp_path / "old" / "name" / "moved.json").write_text(text)
    assert store.moved(OLD) is None
    store.drop(NEW)
    assert store.moved(OLD) is None


def test_an_old_name_is_not_counted_as_a_repo(store: Store):
    store.point(OLD, NEW)
    assert store.summary()["repos"] == 0


def test_a_move_that_cannot_be_written_is_only_forgotten(store: Store, monkeypatch):
    monkeypatch.setattr("archview_hosted.store._write", _full)
    store.point(OLD, NEW)
    assert store.moved(OLD) is None


def _full(path: Path, data: bytes) -> None:
    raise OSError(28, "No space left on device")


def _no_folder_moves(source: str, target: Path) -> None:
    if Path(source).is_dir():
        raise OSError(28, "No space left on device")
    os.rename(source, target)


@pytest.mark.parametrize(
    ("step", "broken"), [("os.replace", _no_folder_moves), ("_write", _full)], ids=["move", "write"]
)
def test_a_rename_that_stops_halfway_leaves_each_folder_its_own_name(
    tmp_path: Path, monkeypatch, step: str, broken: object
):
    """A full disk, or a kill during a redeploy: never one repo's name on another's address."""
    store = Store(tmp_path)
    store.put(saved(repo=OLD), b"x", default=True)
    with monkeypatch.context() as patch:
        patch.setattr(f"archview_hosted.store.{step}", broken)
        with pytest.raises(OSError):
            store.rename(OLD, NEW)

    found = {repo.key: store.find(Ask(repo, None)) for repo in (OLD, NEW)}
    kept = [(key, map_) for key, map_ in found.items() if map_ is not None]
    assert len(kept) == 1
    assert kept[0][0] == kept[0][1].repo.key
    assert store.path(kept[0][1]).read_bytes() == b"x"

    store.rename(OLD, NEW)  # the next job finishes it
    store.drop(NEW)
    assert names(tmp_path) == []


def test_the_folder_says_whose_a_record_is(tmp_path: Path, store: Store):
    store.put(saved(repo=OLD), b"x", default=True)
    file = tmp_path / "old" / "name" / "repo.json"
    file.write_text(file.read_text().replace('"Old"', '"Other"'))

    found = store.find(Ask(OLD, None))

    assert found is not None and found.repo.key == OLD.key


def test_an_old_record_with_no_map_does_not_replace_a_map(store: Store):
    store.put(saved(repo=NEW), b"x", default=True)
    store.opened(OLD)  # a page that opened just as the repo was renamed

    store.rename(OLD, NEW)

    found = store.find(Ask(NEW, None))
    assert found is not None
    assert store.path(found).read_bytes() == b"x"
    assert store.summary()["repos"] == 1


def test_rename_over_an_existing_repo(store: Store):
    store.put(saved(), b"x", default=True)
    other = Repo("a", "b")
    store.put(saved(repo=other), b"y", default=True)
    store.rename(REPO, other)
    found = store.find(Ask(other, None))
    assert found is not None
    assert store.path(found).read_bytes() == b"x"


def test_drop_leaves_no_file_with_the_name(tmp_path: Path, store: Store):
    store.put(saved(), b"x", default=True)
    store.count(REPO, "failed")
    store.drop(REPO)
    store.drop(REPO)
    assert store.find(Ask(REPO, None)) is None
    assert names(tmp_path) == []


def test_anonymous_count_holds_no_name(tmp_path: Path, store: Store):
    store.count(None, "not_found")
    store.count(None, "not_found")
    assert store.summary()["reasons"] == {"not_found": 2}
    assert names(tmp_path) == ["counts.json"]
    assert "encode" not in (tmp_path / "counts.json").read_text().lower()


def test_summary(store: Store):
    other, third = Repo("o", "none"), Repo("o", "idle")
    store.put(saved(), b"x", default=True)
    store.opened(REPO)
    store.opened(other)
    store.count(other, "typescript")
    store.count(REPO, "map")
    store.put(saved(repo=third), b"x", default=True)
    store.count(None, "not_found")
    assert store.summary() == {
        "repos": 3,
        "opened": 2,
        "with_map": 1,
        "share_with_map": 0.5,
        "reasons": {"not_found": 1, "typescript": 1},
    }


def test_summary_of_an_empty_store(store: Store):
    assert store.summary() == {
        "repos": 0,
        "opened": 0,
        "with_map": 0,
        "share_with_map": 0,
        "reasons": {},
    }


@pytest.mark.parametrize(
    "text",
    [
        "{",
        "[]",
        "",
        '{"owner": "Encode"}',
        '{"owner": "Encode", "name": "Uvicorn", "packages": []}',
        '{"owner": "Encode", "name": "Uvicorn", "opens": "x"}',
        '{"owner": "Encode", "name": "Uvicorn", "default": []}',
        '{"owner": "Encode", "name": "Uvicorn", "default": {}}',
        '{"owner": "Encode", "name": "Uvicorn", "opens": 1, "last_outcome": []}',
        '{"owner": "Encode", "name": "Uvicorn", "default": "uvicorn", "packages": {"uvicorn": {}}}',
        '{"owner": "Encode", "name": "Uvicorn", "default": "uvicorn", "packages": {"uvicorn": 3}}',
    ],
)
def test_damaged_repo_json_counts_as_no_map(tmp_path: Path, store: Store, text: str):
    folder = tmp_path / "encode" / "uvicorn"
    folder.mkdir(parents=True)
    (folder / "repo.json").write_text(text)
    assert store.find(Ask(REPO, None)) is None
    assert store.summary()["repos"] in (0, 1)
    store.opened(REPO)
    store.put(saved(), b"x", default=True)
    assert store.find(Ask(REPO, None)) == saved()
    assert json.loads((folder / "repo.json").read_text())["owner"] == "Encode"


def test_damaged_counts_start_again(tmp_path: Path, store: Store):
    (tmp_path / "counts.json").write_text("{")
    assert store.summary()["reasons"] == {}
    store.count(None, "busy")
    assert store.summary()["reasons"] == {"busy": 1}


def test_an_evicted_map_still_counts_as_drawn(tmp_path: Path):
    clock = Clock()
    store = Store(tmp_path, clock=clock)
    store.put(saved(), b"x" * 10, default=True)
    store.opened(REPO)
    store.count(REPO, "map")
    store = Store(tmp_path, limit=5, clock=clock)
    store.put(saved(repo=Repo("o", "new")), b"x" * 10, default=True)
    assert store.find(Ask(REPO, None)) is None
    summary = store.summary()
    assert summary["with_map"] == 1
    assert "map" not in summary["reasons"]


def test_summary_keys_are_sorted(store: Store):
    for outcome in ("typescript", "busy", "not_found"):
        store.count(None, outcome)
    summary = store.summary()
    assert list(summary) == sorted(summary)
    assert list(summary["reasons"]) == ["busy", "not_found", "typescript"]


def test_a_repo_tried_but_never_opened_counts(store: Store):
    store.count(Repo("o", "big"), "too_large")
    store.opened(Repo("o", "plain"))
    summary = store.summary()
    assert summary["opened"] == 2
    assert summary["reasons"] == {"too_large": 1}
    assert summary["with_map"] == 0


def test_a_failed_write_leaves_no_temp_file(tmp_path: Path, store: Store, monkeypatch):
    store.put(saved(), b"x", default=True)
    before = names(tmp_path)

    def broken(source: object, target: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr("archview_hosted.store.os.replace", broken)
    with pytest.raises(OSError):
        store.put(saved(boxes=9), b"yy", default=True)

    assert names(tmp_path) == before
    assert not [name for name in names(tmp_path) if ".tmp-" in name]


def test_a_failed_write_of_the_bytes_leaves_no_temp_file(tmp_path: Path, monkeypatch):
    from archview_hosted import store as store_module

    class Full:
        def __enter__(self) -> "Full":
            return self

        def __exit__(self, *error: object) -> None:
            pass

        def write(self, data: bytes) -> None:
            raise OSError("disk full")

    monkeypatch.setattr(store_module.os, "fdopen", lambda handle, mode: _close(handle) or Full())
    with pytest.raises(OSError):
        store_module._write(tmp_path / "x.json", b"data")

    assert names(tmp_path) == []


def _close(handle: int) -> None:
    os.close(handle)


def test_opened_survives_a_disk_that_will_not_write(store: Store, monkeypatch, caplog):
    def broken(self: Store, repo: Repo, info: dict) -> None:
        raise OSError("read-only file system")

    monkeypatch.setattr(Store, "_write_info", broken)

    store.opened(REPO)
    store.opened(REPO)

    assert len(caplog.records) == 1
    assert "uvicorn" not in caplog.text.lower()


def test_the_limit_is_what_the_store_was_given(tmp_path: Path):
    assert Store(tmp_path, limit=7).limit == 7


def test_a_repo_named_with_a_dot_is_counted_and_evicted(tmp_path: Path):
    clock = Clock()
    dotted = Repo("org", ".github")
    store = Store(tmp_path, clock=clock)
    store.put(saved(repo=dotted), b"x" * 10, default=True)
    store.opened(dotted)

    assert store.summary()["repos"] == 1

    small = Store(tmp_path, limit=15, clock=clock)
    small.put(saved(repo=Repo("org", "other")), b"x" * 10, default=True)

    assert small.find(Ask(dotted, None)) is None
    assert small.find(Ask(Repo("org", "other"), None)) is not None
