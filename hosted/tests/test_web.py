import asyncio
import gzip
import json
import os
import re
import time
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from archkeep_hosted.jobs import Jobs
from archkeep_hosted.names import Ask, Repo, parse_repo
from archkeep_hosted.outcomes import NoMap, Say
from archkeep_hosted.pages import HomeRepo, Pages
from archkeep_hosted.store import FORMAT, Saved, Store
from archkeep_hosted.web import COUNTED_HEADERS, HEALTH, POLICY, create_app

COMMIT = "3f2c1ab" + "0" * 33
OWN = "maps.example"


def wait_until(check: Callable[[], bool], timeout: float = 5.0) -> None:
    end = time.monotonic() + timeout
    while not check():
        assert time.monotonic() < end, "timed out"
        time.sleep(0.002)


def saved_for(repo: Repo, package: str = "pkg") -> Saved:
    return Saved(repo, package, COMMIT, "1", FORMAT, 0.0, 0.0, 3, 2, (package,))


class Drawer:
    def __init__(self) -> None:
        self.calls: list[str] = []
        self.raises: dict[str, Exception] = {}

    def __call__(self, ask: Ask, say: Say) -> Saved:
        self.calls.append(ask.repo.name)
        if ask.repo.name in self.raises:
            raise self.raises[ask.repo.name]
        return saved_for(ask.repo, ask.package or "pkg")


class Site:
    def __init__(self, tmp_path: Path, **options: object) -> None:
        self.store = Store(tmp_path / "maps")
        self.drawer = Drawer()
        self.pages = Pages(
            "https://maps.example",
            (HomeRepo(Repo("pallets", "flask"), "web"),),
            analytics=options.pop("analytics", None),  # type: ignore[arg-type]
        )
        self.jobs = Jobs(self.drawer, per_hour=int(options.pop("per_hour", 10)))  # type: ignore[call-overload]
        blocked = frozenset(options.pop("blocked", ()))  # type: ignore[call-overload]
        header = options.pop("visitor_header", None)
        self.app = create_app(
            self.store,
            self.jobs,
            self.pages,
            blocked=blocked,
            own_host=OWN,
            visitor_header=header,  # type: ignore[arg-type]
            clock=options.pop("clock", time.time),  # type: ignore[arg-type, call-overload]
        )
        self.client = TestClient(self.app)

    def save(self, repo: Repo, package: str = "pkg", default: bool = True) -> Saved:
        saved = saved_for(repo, package)
        self.store.put(saved, gzip.compress(json.dumps({"x": 1}).encode()), default)
        return saved


@pytest.fixture
def site(tmp_path: Path) -> Site:
    return Site(tmp_path)


UVICORN = Repo("encode", "uvicorn")


def test_home_page(site: Site):
    response = site.client.get("/")

    assert response.status_code == 200
    assert "quietly break your architecture</h1>" in response.text


def test_owner_page_fills_the_owner(site: Site):
    response = site.client.get("/encode")

    assert response.status_code == 200
    assert 'value="encode/"' in response.text


def test_a_bad_owner_is_a_404_home_page_with_a_message(site: Site):
    response = site.client.get("/favicon.ico")

    assert response.status_code == 404
    assert "quietly break your architecture</h1>" in response.text
    assert 'role="alert"' in response.text


def test_a_bad_repo_name_is_a_404_home_page(site: Site):
    assert site.client.get("/encode/a%20b").status_code == 404


def test_go_redirects_to_the_repo(site: Site):
    response = site.client.get(
        "/-/go", params={"repo": "https://github.com/encode/uvicorn"}, follow_redirects=False
    )

    assert response.status_code == 302
    assert response.headers["location"] == "/encode/uvicorn"


def test_go_takes_our_own_address(site: Site):
    response = site.client.get(
        "/-/go", params={"repo": "maps.example/encode/uvicorn"}, follow_redirects=False
    )

    assert response.headers["location"] == "/encode/uvicorn"


def test_go_says_when_it_is_not_a_repo(site: Site):
    response = site.client.get("/-/go", params={"repo": "https://example.com/a/b"})

    assert response.status_code == 200
    assert "That is not a GitHub repo." in response.text


def test_go_without_text_says_so_too(site: Site):
    assert "That is not a GitHub repo." in site.client.get("/-/go").text


def test_a_repo_page_with_a_map_is_the_viewer_and_is_counted_once(site: Site):
    site.save(UVICORN)

    response = site.client.get("/encode/uvicorn")

    assert response.status_code == 200
    assert "/-/map/encode/uvicorn?package=pkg" in response.text
    assert site.store.summary()["opened"] == 1


def test_opening_a_repo_page_five_times_starts_no_job(site: Site):
    for _ in range(5):
        response = site.client.get("/encode/uvicorn")
        assert 'id="waiting"' in response.text
    time.sleep(0.05)

    assert site.drawer.calls == []


def test_a_name_with_no_map_writes_nothing_to_disk(site: Site, tmp_path: Path):
    site.client.get("/secret/private-repo")
    site.client.get("/-/maps/secret/private-repo")

    assert not (tmp_path / "maps").exists()


def test_post_starts_a_job_and_the_status_follows(site: Site):
    first = site.client.post("/-/maps/encode/uvicorn")
    wait_until(lambda: site.drawer.calls == ["uvicorn"])
    wait_until(lambda: site.client.get("/-/maps/encode/uvicorn").json()["state"] == "ready")

    assert first.json()["state"] in ("waiting", "working", "ready")
    assert site.client.get("/-/maps/encode/uvicorn").json() == {
        "state": "ready",
        "address": "/encode/uvicorn",
        "commit": COMMIT,
    }


def test_the_ready_address_keeps_the_package(site: Site):
    site.client.post("/-/maps/encode/uvicorn", params={"package": "libs/core"})
    wait_until(
        lambda: (
            site.client.get("/-/maps/encode/uvicorn", params={"package": "libs/core"}).json()[
                "state"
            ]
            == "ready"
        )
    )

    body = site.client.get("/-/maps/encode/uvicorn", params={"package": "libs/core"}).json()

    assert body["address"] == "/encode/uvicorn?package=libs/core"


def test_a_working_status_has_step_and_files(site: Site):
    class Slow(Drawer):
        def __call__(self, ask: Ask, say: Say) -> Saved:
            say("downloaded", 45)
            while not release:
                time.sleep(0.002)
            return super().__call__(ask, say)

    release: list[int] = []
    app = create_app(
        site.store, Jobs(Slow()), site.pages, blocked=frozenset(), own_host=OWN, visitor_header=None
    )
    client = TestClient(app)
    client.post("/-/maps/encode/uvicorn")
    wait_until(lambda: client.get("/-/maps/encode/uvicorn").json().get("files") == 45)

    assert client.get("/-/maps/encode/uvicorn").json() == {
        "state": "working",
        "step": "downloaded",
        "files": 45,
    }
    release.append(1)


def test_a_job_with_no_map_says_none_with_html(site: Site):
    site.drawer.raises["uvicorn"] = NoMap("not_found")
    site.client.post("/-/maps/encode/uvicorn")
    wait_until(lambda: site.client.get("/-/maps/encode/uvicorn").json()["state"] == "none")

    body = site.client.get("/-/maps/encode/uvicorn").json()

    assert body["html"] == site.pages.no_map(UVICORN, NoMap("not_found"))


def test_status_with_no_job_is_404(site: Site):
    assert site.client.get("/-/maps/encode/uvicorn").status_code == 404


def test_a_bad_package_is_404_on_every_address(site: Site):
    site.save(UVICORN)
    for package in ("../x", "", ".hidden"):
        params = {"package": package}
        assert site.client.get("/encode/uvicorn", params=params).status_code == 404
        assert site.client.get("/-/maps/encode/uvicorn", params=params).status_code == 404
        assert site.client.post("/-/maps/encode/uvicorn", params=params).status_code == 404
        assert site.client.get("/-/map/encode/uvicorn", params=params).status_code == 404
    assert site.drawer.calls == []


def test_the_saved_map_is_served_gzipped_with_its_commit(site: Site):
    saved = site.save(UVICORN)

    response = site.client.get("/-/map/encode/uvicorn")

    assert response.status_code == 200
    assert response.json() == {"x": 1}
    assert response.headers["content-type"] == "application/json"
    assert response.headers["content-encoding"] == "gzip"
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["etag"] == f'"{COMMIT}-0"'
    assert site.store.path(saved).exists()


def test_the_saved_map_is_the_stored_bytes(site: Site):
    saved = site.save(UVICORN)
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/-/map/encode/uvicorn",
        "raw_path": b"/-/map/encode/uvicorn",
        "query_string": b"",
        "headers": [],
        "server": ("t", 80),
        "client": ("c", 1),
        "scheme": "http",
        "http_version": "1.1",
    }
    body = b""

    async def receive() -> dict[str, object]:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: dict[str, object]) -> None:
        nonlocal body
        if message["type"] == "http.response.body":
            body += message.get("body", b"")  # type: ignore[operator]

    asyncio.run(site.app(scope, receive, send))  # type: ignore[arg-type]

    assert body == site.store.path(saved).read_bytes()


def test_a_matching_etag_is_304(site: Site):
    site.save(UVICORN)

    response = site.client.get("/-/map/encode/uvicorn", headers={"If-None-Match": f'"{COMMIT}-0"'})

    assert response.status_code == 304
    assert response.headers["etag"] == f'"{COMMIT}-0"'


def test_a_different_etag_gets_the_file(site: Site):
    site.save(UVICORN)

    response = site.client.get("/-/map/encode/uvicorn", headers={"If-None-Match": '"old"'})

    assert response.status_code == 200


def test_no_saved_map_is_404(site: Site):
    assert site.client.get("/-/map/encode/uvicorn").status_code == 404


def test_a_saved_map_whose_file_is_gone_is_404(site: Site):
    saved = site.save(UVICORN)
    site.store.path(saved).unlink()

    assert site.client.get("/-/map/encode/uvicorn").status_code == 404


def test_a_map_of_another_package(site: Site):
    site.save(UVICORN, "a")
    site.save(UVICORN, "b", default=False)

    response = site.client.get("/-/map/encode/uvicorn", params={"package": "b"})

    assert response.status_code == 200


def test_other_spelling_redirects_to_the_saved_one_keeping_the_package(site: Site):
    site.save(UVICORN, "libs/core", default=False)

    kept = site.client.get(
        "/Encode/Uvicorn", params={"package": "libs/core"}, follow_redirects=False
    )

    assert kept.status_code == 302
    assert kept.headers["location"] == "/encode/uvicorn?package=libs/core"


def test_other_spelling_redirects_without_a_package(site: Site):
    site.save(UVICORN)

    response = site.client.get("/Encode/Uvicorn", follow_redirects=False)

    assert response.status_code == 302
    assert response.headers["location"] == "/encode/uvicorn"


def test_an_old_name_goes_to_the_new_one_and_starts_no_job(site: Site):
    new = Repo("Kludex", "uvicorn")
    site.store.point(UVICORN, new)
    site.save(new)

    plain = site.client.get("/encode/uvicorn", follow_redirects=False)
    package = site.client.get("/encode/uvicorn?package=src/pkg", follow_redirects=False)

    assert (plain.status_code, plain.headers["location"]) == (302, "/Kludex/uvicorn")
    assert package.headers["location"] == "/Kludex/uvicorn?package=src/pkg"
    assert site.drawer.calls == []


def test_a_new_repo_at_an_old_name_shows_its_own_map(site: Site):
    site.store.point(UVICORN, Repo("Kludex", "uvicorn"))
    site.save(UVICORN)

    assert site.client.get("/encode/uvicorn", follow_redirects=False).status_code == 200


def test_an_old_name_of_a_blocked_repo_shows_no_map(tmp_path: Path):
    site = Site(tmp_path, blocked=["kludex/uvicorn"])
    new = Repo("Kludex", "uvicorn")
    site.store.point(UVICORN, new)
    site.save(new)

    assert site.client.get("/encode/uvicorn").status_code == 403
    assert site.client.get("/-/map/encode/uvicorn").status_code == 404


def test_a_redirect_is_not_counted(site: Site):
    site.save(UVICORN)
    site.client.get("/Encode/Uvicorn", follow_redirects=False)

    assert site.store.summary()["opened"] == 0


def test_dot_git_redirects(site: Site):
    response = site.client.get("/encode/uvicorn.git", follow_redirects=False)

    assert response.status_code == 302
    assert response.headers["location"] == "/encode/uvicorn"


def test_anything_after_the_repo_redirects_to_the_repo(site: Site):
    response = site.client.get("/encode/uvicorn/tree/master/x?tab=y", follow_redirects=False)

    assert response.status_code == 302
    assert response.headers["location"] == "/encode/uvicorn"


def test_a_bad_name_with_a_tail_is_404(site: Site):
    assert site.client.get("/en%20code/uvicorn/x").status_code == 404


def test_the_repo_page_for_a_blocked_repo_is_403(site: Site, tmp_path: Path):
    blocked = Site(tmp_path, blocked={"encode/uvicorn"})
    blocked.save(UVICORN)

    response = blocked.client.get("/Encode/Uvicorn")

    assert response.status_code == 403
    assert response.text == blocked.pages.no_map_page(Repo("Encode", "Uvicorn"), NoMap("blocked"))
    assert blocked.store.summary()["opened"] == 0


def test_the_saved_file_of_a_blocked_repo_is_403(tmp_path: Path):
    blocked = Site(tmp_path, blocked={"encode/uvicorn"})
    blocked.save(UVICORN)

    assert blocked.client.get("/-/map/encode/uvicorn").status_code == 403


def test_the_json_addresses_of_a_blocked_repo_say_none_and_start_nothing(tmp_path: Path):
    blocked = Site(tmp_path, blocked={"encode/uvicorn"})
    html = blocked.pages.no_map(UVICORN, NoMap("blocked"))

    posted = blocked.client.post("/-/maps/encode/uvicorn")
    asked = blocked.client.get("/-/maps/encode/uvicorn")
    time.sleep(0.05)

    for response in (posted, asked):
        assert response.status_code == 200
        assert response.json() == {"state": "none", "html": html}
    assert blocked.drawer.calls == []


def test_a_repo_that_is_not_blocked_next_to_a_blocked_one(tmp_path: Path):
    other = Site(tmp_path, blocked={"encode/uvicorn"})

    assert other.client.get("/encode/starlette").status_code == 200


def test_different_real_ips_are_one_visitor(tmp_path: Path):
    site = Site(tmp_path, per_hour=1)

    site.client.post("/-/maps/o/a", headers={"X-Real-IP": "1.1.1.1"})
    second = site.client.post("/-/maps/o/b", headers={"X-Real-IP": "2.2.2.2"})

    assert second.json()["state"] == "none"
    refusal = NoMap("hourly", minutes=60)
    assert second.json()["html"] == site.pages.no_map(Repo("o", "b"), refusal)


def test_the_visitor_header_tells_visitors_apart(tmp_path: Path):
    site = Site(tmp_path, per_hour=1, visitor_header="X-Real-IP")

    site.client.post("/-/maps/o/a", headers={"X-Real-IP": "1.1.1.1"})
    other = site.client.post("/-/maps/o/b", headers={"X-Real-IP": "2.2.2.2"})
    same = site.client.post("/-/maps/o/c", headers={"X-Real-IP": "1.1.1.1"})

    assert other.json()["state"] != "none"
    assert same.json()["state"] == "none"


def test_the_visitor_header_missing_falls_back_to_the_connection(tmp_path: Path):
    site = Site(tmp_path, per_hour=1, visitor_header="X-Real-IP")

    site.client.post("/-/maps/o/a")
    second = site.client.post("/-/maps/o/b")

    assert second.json()["state"] == "none"


def test_check_is_honoured_only_when_a_map_is_saved_and_an_hour_old(tmp_path: Path):
    site = Site(tmp_path, per_hour=1, clock=lambda: 10_000.0)
    site.save(Repo("o", "b"))  # checked at 0.0: older than an hour
    site.client.post("/-/maps/o/a")

    checked = site.client.post("/-/maps/o/b", params={"check": "1"})
    forged = site.client.post("/-/maps/o/c", params={"check": "1"})

    assert checked.json()["state"] != "none"
    assert forged.json()["state"] == "none"
    wait_until(lambda: "b" in site.drawer.calls)
    assert "c" not in site.drawer.calls


def test_a_fresh_map_is_answered_ready_and_starts_no_job(tmp_path: Path):
    site = Site(tmp_path, clock=lambda: 3_000.0)
    saved = site.save(Repo("o", "b"))

    answer = site.client.post("/-/maps/o/b", params={"check": "1"})

    assert answer.json() == {"state": "ready", "address": "/o/b", "commit": saved.commit}
    time.sleep(0.05)
    assert site.drawer.calls == []


def test_an_hour_old_check_does_not_spend_the_visitors_count(tmp_path: Path):
    site = Site(tmp_path, per_hour=1, clock=lambda: 10_000.0)
    site.save(Repo("o", "b"))

    site.client.post("/-/maps/o/b", params={"check": "1"})
    wait_until(lambda: "b" in site.drawer.calls)
    other = site.client.post("/-/maps/o/z")

    assert other.json()["state"] != "none"


def test_every_spelling_of_the_package_joins_one_check_job(tmp_path: Path):
    site = Site(tmp_path, clock=lambda: 10_000.0)
    site.save(Repo("o", "b"))

    for package in (None, "pkg", "Pkg", "PKG"):
        params = {"check": "1"} | ({"package": package} if package else {})
        answer = site.client.post("/-/maps/o/b", params=params)
        assert answer.json()["state"] != "none", package

    wait_until(lambda: "b" in site.drawer.calls)
    time.sleep(0.05)
    assert site.drawer.calls == ["b"]


def test_no_map_makes_a_check_an_ordinary_limited_ask(tmp_path: Path):
    site = Site(tmp_path, per_hour=1, clock=lambda: 10_000.0)

    first = site.client.post("/-/maps/o/a", params={"check": "1"})
    second = site.client.post("/-/maps/o/b", params={"check": "1"})

    assert first.json()["state"] != "none"
    assert second.json()["state"] == "none"


def test_the_policy_and_headers_are_on_every_response(site: Site):
    site.save(UVICORN)
    addresses = [
        "/",
        "/encode",
        "/encode/uvicorn",
        "/encode/uvicorn/x",
        "/_health",
        "/-/map/encode/uvicorn",
        "/-/maps/encode/uvicorn",
        "/-/site/site.css",
        "/-/ui/app.js",
        "/-/ui/missing.js",
        "/nope%20nope/x",
    ]
    for address in addresses:
        response = site.client.get(address, follow_redirects=False)
        assert response.headers["content-security-policy"] == POLICY, address
        assert response.headers["x-content-type-options"] == "nosniff", address
        assert response.headers["referrer-policy"] == "no-referrer", address


def test_the_policy_text():
    assert POLICY == (
        "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' "
        "'unsafe-inline'; img-src 'self' data:; media-src 'self'; connect-src 'self' "
        "https://raw.githubusercontent.com; form-action 'self'; base-uri 'none'; "
        "frame-ancestors 'none'"
    )


def test_only_the_counted_pages_let_the_visit_counter_in(tmp_path: Path):
    site = Site(tmp_path, analytics="abc123")
    site.save(UVICORN)
    policy = COUNTED_HEADERS["Content-Security-Policy"]
    assert (
        policy.replace(" https://static.cloudflareinsights.com/beacon.min.js", "").replace(
            " https://cloudflareinsights.com", ""
        )
        == POLICY
    )

    for address in ("/", "/encode/uvicorn"):
        response = site.client.get(address)
        assert "cf-beacon" in response.text, address
        assert response.headers["content-security-policy"] == policy, address
        assert response.headers["referrer-policy"] == "strict-origin", address
    for address in ("/someone", "/someone/private", "/-/go?repo=x", "/nope%20nope/x"):
        response = site.client.get(address)
        assert "cf-beacon" not in response.text, address
        assert response.headers["content-security-policy"] == POLICY, address
        assert response.headers["referrer-policy"] == "no-referrer", address


def test_the_video_can_be_read_in_parts(site: Site):
    """Safari plays a video only from a server that answers a range."""
    response = site.client.get("/-/site/demo.mp4", headers={"Range": "bytes=0-99"})

    assert response.status_code == 206
    assert response.headers["content-type"] == "video/mp4"
    assert len(response.content) == 100


def test_health_says_ok_and_is_not_counted(site: Site):
    response = site.client.get("/_health")

    assert (response.status_code, response.text) == (200, "ok")
    assert site.store.summary()["opened"] == 0


def test_the_health_address_is_one_railway_takes_and_no_github_owner_can_have():
    assert re.fullmatch(r"[A-Za-z0-9/_]+", HEALTH)
    assert parse_repo(HEALTH.strip("/"), "x") is None


def test_static_files(site: Site):
    assert site.client.get("/-/ui/app.js").status_code == 200
    assert site.client.get("/-/site/site.css").status_code == 200


ROOT = Path(__file__).resolve().parents[2] / "src" / "archkeep"
SITE = Path(__file__).resolve().parents[1] / "src" / "archkeep_hosted" / "site"


def call(site: Site, path: str) -> tuple[int, dict[bytes, bytes]]:
    """GET a path as the server would pass it on, with no client to tidy the dots."""
    sent: list[dict[str, object]] = []
    scope = {
        "type": "http",
        "method": "GET",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "headers": [],
        "server": ("t", 80),
        "client": ("c", 1),
        "scheme": "http",
        "http_version": "1.1",
    }

    async def receive() -> dict[str, object]:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: dict[str, object]) -> None:
        sent.append(message)

    asyncio.run(site.app(scope, receive, send))  # type: ignore[arg-type]
    return int(sent[0]["status"]), dict(sent[0]["headers"])  # type: ignore[call-overload,arg-type]


@pytest.mark.parametrize(
    ("path", "target"),
    [
        ("/-/ui/../cli.py", ROOT / "cli.py"),
        ("/-/ui/../server/app.py", ROOT / "server" / "app.py"),
        ("/-/site/../web.py", SITE.parent / "web.py"),
    ],
)
def test_traversal_in_the_raw_path_is_404(site: Site, path: str, target: Path):
    assert target.is_file()  # the guard is what answers 404, not a missing file

    assert call(site, path)[0] == 404


def test_encoded_traversal_is_404(site: Site):
    assert (ROOT / "cli.py").is_file()
    assert site.client.get("/-/ui/%2e%2e/cli.py").status_code == 404
    assert site.client.get("/-/ui/..%2fcli.py").status_code == 404
    assert call(site, "/-/ui/%2e%2e/cli.py")[0] == 404


@pytest.mark.parametrize("path", ["/-/ui/app.js", "/-/site/site.css", "/-/ui/nope.js"])
def test_static_files_are_revalidated(site: Site, path: str):
    first = site.client.get(path)

    assert first.headers["cache-control"] == "no-cache"
    etag = first.headers.get("etag")
    if etag:
        again = site.client.get(path, headers={"If-None-Match": etag})
        assert again.status_code == 304
        assert again.headers["cache-control"] == "no-cache"


def test_a_rebake_at_the_same_commit_gets_the_new_body(site: Site):
    site.save(UVICORN)
    old = site.client.get("/-/map/encode/uvicorn").headers["etag"]
    rebaked = Saved(UVICORN, "pkg", COMMIT, "2", FORMAT, 5.0, 5.0, 3, 2, ("pkg",))
    site.store.put(rebaked, gzip.compress(json.dumps({"x": 2}).encode()), True)

    response = site.client.get("/-/map/encode/uvicorn", headers={"If-None-Match": old})

    assert response.status_code == 200
    assert response.json() == {"x": 2}
    assert response.headers["etag"] == f'"{COMMIT}-5"'


def test_a_cross_site_post_starts_no_job(site: Site):
    for headers in (
        {"Sec-Fetch-Site": "cross-site"},
        {"Origin": "https://evil.example"},
        {"Origin": "null"},
        {"Origin": "http://[unclosed"},
        {"Origin": "https://maps.example.evil.example"},
    ):
        response = site.client.post("/-/maps/o/a", headers=headers)
        assert response.status_code == 403, headers
    time.sleep(0.05)
    assert site.drawer.calls == []


def test_a_post_from_our_own_page_is_allowed(site: Site):
    headers = {"Sec-Fetch-Site": "same-origin", "Origin": "https://maps.example"}

    response = site.client.post("/-/maps/o/a", headers=headers)

    assert response.status_code == 200
    wait_until(lambda: site.drawer.calls == ["a"])


def test_our_own_page_on_a_second_domain_is_allowed(site: Site):
    headers = {"Sec-Fetch-Site": "same-origin", "Origin": "https://maps.up.railway.app"}

    response = site.client.post("/-/maps/o/a", headers=headers)

    assert response.status_code == 200
    wait_until(lambda: site.drawer.calls == ["a"])


def test_a_post_from_a_sibling_domain_starts_no_job(site: Site):
    headers = {"Sec-Fetch-Site": "same-site", "Origin": "https://other.example"}

    assert site.client.post("/-/maps/o/a", headers=headers).status_code == 403


def test_a_post_with_neither_header_is_allowed(site: Site):
    assert site.client.post("/-/maps/o/a").status_code == 200


def test_a_slash_after_the_owner_answers_like_the_owner_without_a_redirect(site: Site):
    response = site.client.get("/encode/", headers={"Host": "evil.example"}, follow_redirects=False)

    assert response.status_code == 200
    assert 'value="encode/"' in response.text
    assert "location" not in response.headers


def test_no_redirect_takes_its_address_from_the_host_header(site: Site):
    site.save(UVICORN)
    for address in ("/encode/uvicorn/", "/encode/uvicorn/x/", "/_health/", "/nope/"):
        response = site.client.get(
            address, headers={"Host": "evil.example"}, follow_redirects=False
        )
        assert "evil.example" not in response.headers.get("location", ""), address
        if "location" in response.headers:
            assert response.headers["location"].startswith("/"), address


@pytest.mark.skipif(os.geteuid() == 0, reason="root can write anywhere")
def test_a_read_only_repo_folder_still_serves_the_viewer(site: Site, caplog):
    site.save(UVICORN)
    folder = site.store.path(saved_for(UVICORN)).parent
    folder.chmod(0o555)
    try:
        for _ in range(2):
            response = site.client.get("/encode/uvicorn")
            assert response.status_code == 200
            assert 'name="archkeep-hosted"' in response.text
            assert response.headers["content-security-policy"] == POLICY
    finally:
        folder.chmod(0o755)
    assert len(caplog.records) == 1  # logged once
    assert "uvicorn" not in caplog.text.lower()
