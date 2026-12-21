import json
import logging
from pathlib import Path

import pytest
from fake_github import FakeGitHub

from archview_hosted import main as main_module
from archview_hosted.github import GitHub
from archview_hosted.main import (
    Settings,
    build,
    configure_logging,
    parse_blocked,
    queue_home,
    read_blocked,
    read_settings,
    server_config,
)
from archview_hosted.names import Ask, Repo
from archview_hosted.pages import HomeRepo
from archview_hosted.store import Saved, Store

TOKEN = "ghp_NotARealTokenJustATestValue123"


def settings(tmp_path: Path, **changes: object) -> Settings:
    fields: dict[str, object] = {
        "address": "http://localhost:8000",
        "data": tmp_path / "data",
        "token": None,
        "port": 8000,
        "host": "127.0.0.1",
        "visitor_header": None,
    }
    return Settings(**{**fields, **changes})  # type: ignore[arg-type]


def test_the_settings_have_defaults():
    found = read_settings({})

    assert found.port == 8000
    assert found.address == "http://localhost:8000"
    assert found.data == Path("./data")
    assert found.token is None
    assert found.host == "127.0.0.1"
    assert found.visitor_header is None


def test_the_settings_are_read_from_the_environment():
    env = {
        "HOSTED_ADDRESS": "https://maps.example/",
        "HOSTED_DATA": "/var/maps",
        "GITHUB_TOKEN": TOKEN,
        "PORT": "9100",
        "HOSTED_HOST": "0.0.0.0",
        "HOSTED_VISITOR_HEADER": "X-Real-IP",
    }

    found = read_settings(env)

    assert found == Settings(
        "https://maps.example", Path("/var/maps"), TOKEN, 9100, "0.0.0.0", "X-Real-IP"
    )


def test_the_default_address_follows_the_port():
    assert read_settings({"PORT": "9100"}).address == "http://localhost:9100"


def test_an_empty_token_is_no_token():
    assert read_settings({"GITHUB_TOKEN": ""}).token is None


def test_the_token_is_not_in_the_settings_text(tmp_path):
    assert TOKEN not in repr(settings(tmp_path, token=TOKEN))


def test_the_blocked_list_skips_comments_and_blank_lines_and_lowers_case():
    text = "# a comment\n\nOwner/Name\n  other/Repo  \n"

    assert parse_blocked(text) == frozenset({"owner/name", "other/repo"})


def test_the_packaged_blocked_list_loads():
    assert all(entry == entry.lower() and "/" in entry for entry in read_blocked())


def test_home_repos_without_a_map_are_queued_for_the_start(tmp_path):
    store = Store(tmp_path)
    saved = Saved(Repo("pallets", "flask"), "flask", "a" * 40, "1", 1, 0.0, 0.0, 1, 0, ("flask",))
    store.put(saved, b"{}", default=True)
    asked: list[tuple[Ask, str, bool]] = []

    class Jobs:
        def ask(self, ask: Ask, visitor: str, check: bool = False) -> None:
            asked.append((ask, visitor, check))

    home = (
        HomeRepo(Repo("pallets", "flask"), "web"),
        HomeRepo(Repo("psf", "requests"), "http"),
    )

    queue_home(store, Jobs(), home)  # type: ignore[arg-type]

    assert asked == [(Ask(Repo("psf", "requests"), None), "start", True)]


def test_all_twelve_home_repos_are_queued_past_the_hourly_limit(tmp_path):
    with FakeGitHub("a/b", {"b/__init__.py": ""}) as fake:
        app = build(settings(tmp_path), GitHub(api=fake.address, archives=fake.address))

        queue_home(app.state.store, app.state.jobs, main_module.read_home())

        assert len(main_module.read_home()) == 12
        for repo in main_module.read_home():
            status = app.state.jobs.status(Ask(repo.repo, None))
            assert status is not None and status.problem is None


def test_the_access_log_is_off(tmp_path):
    app = build(settings(tmp_path), GitHub())

    config = server_config(app, settings(tmp_path, port=9100, host="0.0.0.0"))

    assert config.access_log is False
    assert (config.host, config.port) == ("0.0.0.0", 9100)


def test_the_http_client_does_not_log_requests():
    logging.getLogger("httpx2").setLevel(logging.DEBUG)

    configure_logging()

    assert logging.getLogger("httpx2").level == logging.WARNING
    assert logging.getLogger("httpx").level == logging.WARNING


def test_the_token_is_in_no_log_line_and_no_error(tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    with FakeGitHub("o/r", {"r/__init__.py": ""}) as fake:
        app = build(
            settings(tmp_path, token=TOKEN), GitHub(TOKEN, api=fake.address, archives=fake.address)
        )
        for name in ("r", "missing"):
            status = app.state.jobs.ask(Ask(Repo("o", name), None), "visitor")
            while status.state in ("waiting", "working"):
                status = app.state.jobs.status(Ask(Repo("o", name), None)) or status

    assert TOKEN not in caplog.text
    assert TOKEN not in repr(app.state.jobs) + repr(app.state.store)


def test_a_token_that_cannot_be_a_header_is_refused_without_showing_it():
    with pytest.raises(ValueError) as error:
        GitHub("bad token\n")

    assert "bad token" not in str(error.value)


def test_stats_prints_the_summary_as_sorted_json(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("HOSTED_DATA", str(tmp_path / "data"))

    main_module.main(["stats"])

    printed = capsys.readouterr().out
    assert json.loads(printed) == Store(tmp_path / "data").summary()
    assert printed == json.dumps(json.loads(printed), indent=2, sort_keys=True) + "\n"


def test_serve_is_the_default_command(tmp_path, monkeypatch):
    monkeypatch.setenv("HOSTED_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("PORT", "9101")
    ran: list[object] = []

    class Server:
        def __init__(self, config: object) -> None:
            ran.append(config)

        def run(self) -> None:
            ran.append("run")

    monkeypatch.setattr(main_module.uvicorn, "Server", Server)
    monkeypatch.setattr(main_module, "queue_home", lambda *args: None)  # no GitHub here

    main_module.main([])

    assert ran[1] == "run"
    assert ran[0].port == 9101  # type: ignore[attr-defined]
    assert ran[0].access_log is False  # type: ignore[attr-defined]


def test_an_unknown_command_says_how_to_use_it(tmp_path, monkeypatch):
    monkeypatch.setenv("HOSTED_DATA", str(tmp_path / "data"))

    with pytest.raises(SystemExit) as stop:
        main_module.main(["frobnicate"])

    assert "usage" in str(stop.value)
