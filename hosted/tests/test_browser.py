"""The real service in a real browser, against a local fake GitHub.

Playwright's own Chromium is used if it is installed, else the installed Chrome. With
neither, the tests skip, unless HOSTED_REQUIRE_BROWSER is set (CI), where that is an error.
Nothing here reaches the network: raw.githubusercontent.com is answered by a route."""

import os
import socket
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

import pytest
import uvicorn
from fake_github import SHA, FakeGitHub
from playwright.sync_api import Browser, BrowserContext, Page, Route, expect, sync_playwright
from playwright.sync_api import Error as PlaywrightError

from archkeep_hosted.github import GitHub
from archkeep_hosted.main import Settings, build, server_config

REPO = "encode/uvicorn"
FILES = {
    "uvicorn/__init__.py": "from uvicorn.main import run\n",
    "uvicorn/main.py": "from uvicorn import config, server\n\n\ndef run():\n    pass\n",
    "uvicorn/config.py": "import os\n\nHOST = os.environ\n",
    "uvicorn/server.py": "from uvicorn import config\nfrom uvicorn.protocols import http\n",
    "uvicorn/protocols/__init__.py": "",
    "uvicorn/protocols/http.py": "from uvicorn import config\n\nHTTP_MODULE_TEXT = 1\n",
    "uvicorn/protocols/websockets.py": "from uvicorn.protocols import http\n",
}
POLICY_WATCH = """
document.addEventListener("securitypolicyviolation", (e) =>
  console.error("POLICY VIOLATION " + e.violatedDirective + " " + e.blockedURI));
"""
WIDE = {"width": 1280, "height": 800}
NARROW = {"width": 375, "height": 812}


def _open_browser(playwright) -> Browser | None:
    for options in ({}, {"channel": "chrome"}):
        try:
            return playwright.chromium.launch(**options)
        except PlaywrightError:
            continue
    return None


@pytest.fixture(scope="module")
def browser() -> Iterator[Browser]:
    with sync_playwright() as playwright:
        found = _open_browser(playwright)
        if found is None:
            if os.environ.get("HOSTED_REQUIRE_BROWSER"):
                pytest.fail("HOSTED_REQUIRE_BROWSER is set but no browser could be started")
            pytest.skip("neither Playwright's Chromium nor Chrome is installed")
        yield found
        found.close()


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


@contextmanager
def _serving(data: Path, analytics: str | None = None) -> Iterator[str]:
    port = _free_port()
    address = f"http://127.0.0.1:{port}"
    settings = Settings(address, data, None, port, "127.0.0.1", None, analytics=analytics)
    with FakeGitHub(REPO, FILES) as fake:
        app = build(settings, GitHub(api=fake.address, archives=fake.address))
        server = uvicorn.Server(server_config(app, settings))
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        deadline = time.monotonic() + 10
        while not server.started:
            assert time.monotonic() < deadline, "the service did not start"
            time.sleep(0.02)
        yield settings.address
        server.should_exit = True
        thread.join(10)


@pytest.fixture(scope="module")
def service(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    with _serving(tmp_path_factory.mktemp("data")) as address:
        yield address


def _raw(route: Route) -> None:
    """The text of a module, as raw.githubusercontent.com would send it."""
    path = urlsplit(route.request.url).path.split("/")  # "", owner, name, commit, ...
    assert path[1:3] == REPO.split("/") and path[3] == SHA
    text = FILES.get("/".join(path[4:]))
    if text is None:
        route.fulfill(status=404, body="not found")
    else:
        route.fulfill(body=text, content_type="text/plain")


@pytest.fixture
def context(browser: Browser, service: str) -> Iterator[BrowserContext]:
    made = browser.new_context(viewport=WIDE, accept_downloads=True)
    made.add_init_script(POLICY_WATCH)
    made.route("https://raw.githubusercontent.com/**", _raw)
    # Anything else that leaves for the network is a failure, not a slow test.
    made.route(
        lambda url: urlsplit(url).hostname not in ("127.0.0.1", "raw.githubusercontent.com"),
        lambda route: route.abort(),
    )
    yield made
    made.close()


@pytest.fixture
def page(context: BrowserContext) -> Iterator[Page]:
    """A page that fails its test on a console error or a policy violation."""
    made = context.new_page()
    problems: list[str] = []
    made.on("console", lambda m: problems.append(m.text) if m.type == "error" else None)
    made.on("pageerror", lambda error: problems.append(str(error)))
    yield made
    assert problems == []


def _open_map(page: Page, service: str) -> None:
    page.goto(f"{service}/{REPO}")
    page.wait_for_selector("#graph svg g.node", timeout=60_000)


def test_the_map_is_drawn_after_the_waiting_page(page: Page, service: str):
    _open_map(page, service)

    assert page.url == f"{service}/{REPO}"
    assert page.locator("g.node").count() >= 3
    assert page.locator(".hosted-place").inner_text().startswith(REPO)


def test_a_package_opens_and_a_module_shows_its_text(page: Page, service: str):
    _open_map(page, service)

    page.locator("g.node.package", has_text="protocols").click()
    page.locator("g.node", has_text="http").first.wait_for()
    page.locator("g.node", has_text="http").first.click()

    page.locator("#panel").wait_for(state="visible")
    expect(page.locator("#panel-body")).to_contain_text("HTTP_MODULE_TEXT")


def test_the_view_exports_as_a_png_that_is_not_empty(page: Page, service: str):
    _open_map(page, service)

    page.locator("#export-menu summary").click()
    with page.expect_download() as download:
        page.locator('[data-export="png"]').click()

    path = download.value.path()
    assert path is not None and Path(path).stat().st_size > 100
    assert Path(path).read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_about_stays_closed_and_opens_on_a_click(page: Page, service: str):
    _open_map(page, service)
    page.locator("#about").wait_for(state="visible")

    assert page.locator("#panel").is_hidden()
    page.locator("#about").click()

    page.locator("#panel").wait_for(state="visible")
    assert "never" in page.locator("#panel-body").inner_text()


def test_run_it_on_your_code_opens_its_panel(page: Page, service: str):
    _open_map(page, service)

    page.locator("#run-yours").click()

    page.locator("#panel").wait_for(state="visible")
    assert "uvx archkeep ." in page.locator("#panel-body").inner_text()


def _reach(page: Page, selector: str) -> None:
    """The element is on screen, or inside the narrow menu once that is open."""
    target = page.locator(selector)
    if not target.is_visible():
        page.locator("#more summary").click()
    target.wait_for(state="visible")


def _overflowing(page: Page) -> list[str]:
    return page.evaluate(
        """() => {
          const width = document.documentElement.clientWidth;
          const out = [];
          for (const el of document.querySelectorAll("body *")) {
            if (el.closest("#graph, #legend, svg")) continue;
            const box = el.getBoundingClientRect();
            if (box.width && box.right > width + 1) {
              out.push(el.tagName + "#" + el.id + "." + el.className);
            }
          }
          if (document.documentElement.scrollWidth > width) out.push("page scrolls sideways");
          return out;
        }"""
    )


def test_at_375_px_the_header_is_reachable_and_nothing_overflows(page: Page, service: str):
    page.set_viewport_size(NARROW)
    _open_map(page, service)

    _reach(page, ".hosted-place")
    assert page.locator(".hosted-place").bounding_box() is not None
    assert _overflowing(page) == []
    _reach(page, "#run-yours")
    page.locator("#run-yours").click()
    page.locator("#panel").wait_for(state="visible")
    assert _overflowing(page) == []
    page.locator("#panel-close").click()
    _reach(page, "#about")
    page.locator("#about").click()
    page.locator("#panel").wait_for(state="visible")
    assert _overflowing(page) == []


def test_the_home_pages_video_plays(page: Page, service: str):
    page.goto(f"{service}/")

    # Waited for in the page: wait_for_function needs an eval, which the policy refuses.
    played = page.evaluate(
        """() => new Promise((done) => {
            const video = document.querySelector("video");
            video.muted = true;
            video.ontimeupdate = () => video.currentTime > 0 && done(true);
            video.play().catch((error) => done(String(error)));
            setTimeout(() => done("no progress"), 15000);
        })"""
    )

    assert played is True


def test_the_visit_counter_reports_home_and_maps_but_no_repo_without_one(
    page: Page, context: BrowserContext, tmp_path: Path
):
    """A stand-in for Cloudflare's script, sent and answered the way the real one is."""
    script = """
      const { token } = JSON.parse(document.querySelector("[data-cf-beacon]").dataset.cfBeacon);
      fetch("https://cloudflareinsights.com/cdn-cgi/rum", {
        method: "POST", keepalive: true, headers: { "content-type": "application/json" },
        body: JSON.stringify({ token, path: location.pathname }) });
    """
    allow = {"access-control-allow-origin": "*", "access-control-allow-headers": "content-type"}
    seen: list[tuple[str | None, str | None]] = []

    def report(route: Route) -> None:
        if route.request.method == "POST":
            seen.append((route.request.post_data, route.request.header_value("referer")))
        route.fulfill(status=204, headers=allow)

    context.route(
        "https://static.cloudflareinsights.com/beacon.min.js",
        lambda route: route.fulfill(body=script, content_type="text/javascript", headers=allow),
    )
    context.route("https://cloudflareinsights.com/cdn-cgi/rum", report)

    with _serving(tmp_path, analytics="abc123") as address:
        page.goto(f"{address}/nobody/nothing")
        expect(page.locator("#waiting-message")).to_contain_text("no public repo")
        page.goto(f"{address}/")
        page.wait_for_load_state("networkidle")
        _open_map(page, address)
        page.wait_for_load_state("networkidle")

    paths = ["/", f"/{REPO}"]
    assert seen == [(f'{{"token":"abc123","path":"{p}"}}', f"{address}/") for p in paths]


def test_the_policy_watch_reports_a_violation(context: BrowserContext, service: str):
    """The watch itself works, so a quiet run means something."""
    own = context.new_page()
    seen: list[str] = []
    own.on("console", lambda m: seen.append(m.text) if m.type == "error" else None)
    own.goto(f"{service}/")

    own.evaluate(
        "document.dispatchEvent(new SecurityPolicyViolationEvent("
        "'securitypolicyviolation', {violatedDirective: 'x', blockedURI: 'y'}))"
    )

    assert any(text.startswith("POLICY VIOLATION") for text in seen)


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_a_repo_with_no_map_gets_one_plain_answer(page: Page, service: str, scheme):
    page.emulate_media(color_scheme=scheme)
    page.goto(f"{service}/nobody/nothing")
    message = page.locator("#waiting-message")
    expect(message).to_contain_text("GitHub has no public repo called nobody/nothing.")

    assert page.locator("h1:visible").all_inner_texts() == ["nobody/nothing"]
    assert page.locator("#steps").is_hidden()
    assert page.locator("code:visible", has_text="uvx archkeep .").count() == 1
    colour = "e => getComputedStyle(e).color"
    assert message.evaluate(colour) == page.locator("body").evaluate(colour)
