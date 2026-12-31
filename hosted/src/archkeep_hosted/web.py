"""The addresses: pages, the small API behind the waiting page, and the saved map files."""

import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from urllib.parse import quote, urlsplit

from fastapi import FastAPI, Query, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from archkeep.server.app import UI
from archkeep_hosted.jobs import Jobs, Status
from archkeep_hosted.names import Ask, Repo, is_package_path, parse_repo, repo_from_text
from archkeep_hosted.outcomes import NoMap
from archkeep_hosted.pages import BEACON, Pages
from archkeep_hosted.store import Saved, Store


def _policy(script: str = "", connect: str = "") -> str:
    return (
        f"default-src 'none'; script-src 'self' 'wasm-unsafe-eval'{script}; style-src 'self' "
        "'unsafe-inline'; img-src 'self' data:; media-src 'self'; connect-src 'self' "
        f"https://raw.githubusercontent.com{connect}; form-action 'self'; base-uri 'none'; "
        "frame-ancestors 'none'"
    )


POLICY = _policy()
_HEADERS = {
    "Content-Security-Policy": POLICY,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}
# For the pages that carry the visit counter. It ignores a report with no Referer, so they send
# the site's own address, never the page's path.
COUNTED_HEADERS = {
    "Content-Security-Policy": _policy(f" {BEACON}", " https://cloudflareinsights.com"),
    "Referrer-Policy": "strict-origin",
}
# Not under /-/: Railway's health check takes only letters, digits, "/" and "_". No GitHub
# owner starts with "_", so it hides no repo.
HEALTH = "/_health"
_REVALIDATED = ("/-/ui/", "/-/site/")
_SITE = Path(__file__).parent / "site"
_HOUR = 3600.0


class _Missing(Exception):
    """A name or package that cannot exist: answered with the home page and a 404."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def create_app(
    store: Store,
    jobs: Jobs,
    pages: Pages,
    *,
    blocked: frozenset[str],
    own_host: str,
    visitor_header: str | None,
    clock: Callable[[], float] = time.time,
) -> FastAPI:
    """Nothing here logs or stores a name that has no saved map: it may be a private repo."""
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False)
    web = _Web(store, jobs, pages, blocked, own_host, visitor_header, clock)
    app.middleware("http")(_with_headers)
    app.add_exception_handler(_Missing, web.missing)  # type: ignore[arg-type]
    _routes(app, web)
    return app


async def _with_headers(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    response = await call_next(request)
    for name, value in _HEADERS.items():
        response.headers.setdefault(name, value)
    if request.url.path.startswith(_REVALIDATED):
        response.headers["Cache-Control"] = "no-cache"  # a redeploy must not mix old and new files
    return response


def _routes(app: FastAPI, web: "_Web") -> None:
    app.get(HEALTH)(web.health)
    app.get("/-/go")(web.go)
    app.mount("/-/ui", StaticFiles(directory=UI), name="ui")
    app.mount("/-/site", StaticFiles(directory=_SITE), name="site")
    app.post("/-/maps/{owner}/{name}")(web.ask)
    app.get("/-/maps/{owner}/{name}")(web.status)
    app.get("/-/map/{owner}/{name}")(web.map_file)
    app.get("/")(web.home)
    app.get("/{owner}")(web.owner)
    app.get("/{owner}/")(web.owner)  # no redirect: a redirect would be built from the Host header
    app.get("/{owner}/{name}")(web.repo)
    app.get("/{owner}/{name}/{rest:path}")(web.tail)


class _Web:
    def __init__(
        self,
        store: Store,
        jobs: Jobs,
        pages: Pages,
        blocked: frozenset[str],
        own_host: str,
        visitor_header: str | None,
        clock: Callable[[], float],
    ):
        self._store = store
        self._jobs = jobs
        self._pages = pages
        self._blocked = blocked
        self._own_host = own_host
        self._visitor_header = visitor_header
        self._clock = clock

    def missing(self, request: Request, error: _Missing) -> Response:
        return HTMLResponse(self._pages.home(message=error.message), status_code=404)

    def health(self) -> Response:
        return PlainTextResponse("ok")

    def home(self) -> Response:
        return self._countable(self._pages.home())

    def owner(self, owner: str) -> Response:
        if parse_repo(owner, "x") is None:
            raise _Missing("There is no such GitHub owner.")
        return HTMLResponse(self._pages.home(filled=f"{owner}/"))

    def go(self, repo: str = "") -> Response:
        found = repo_from_text(repo, self._own_host)
        if found is None:
            return HTMLResponse(self._pages.home(message="That is not a GitHub repo."))
        return RedirectResponse(f"/{found}", status_code=302)

    def repo(self, owner: str, name: str, package: str | None = Query(None)) -> Response:
        if name.endswith(".git"):
            return self.tail(owner, name, "")
        ask = _ask(owner, name, package)
        if ask.repo.key in self._blocked:
            return self._refused(ask.repo)
        saved = self._store.find(ask)
        if saved is None:
            return self._unsaved(ask)
        if str(saved.repo) != str(ask.repo):
            return RedirectResponse(_address(saved.repo, ask.package), status_code=302)
        self._store.opened(saved.repo)
        return self._countable(self._pages.viewer(saved))

    def _countable(self, page: str) -> Response:
        """Only for a page whose address names no repo without a map."""
        return HTMLResponse(page, headers=COUNTED_HEADERS if self._pages.counted else None)

    def _unsaved(self, ask: Ask) -> Response:
        moved = self._store.moved(ask.repo)
        if moved is not None:  # the new name's page has the map, and its own checks
            return RedirectResponse(_address(moved, ask.package), status_code=302)
        return HTMLResponse(self._pages.waiting(ask))

    def tail(self, owner: str, name: str, rest: str) -> Response:
        found = parse_repo(owner, name)
        if found is None:
            raise _Missing("That is not a GitHub repo.")
        return RedirectResponse(f"/{found}", status_code=302)

    def ask(
        self,
        request: Request,
        owner: str,
        name: str,
        package: str | None = Query(None),
        check: str | None = Query(None),
    ) -> Response:
        if _foreign(request, self._own_host):
            return PlainTextResponse("cross-site", status_code=403)
        ask = _ask(owner, name, package)
        if ask.repo.key in self._blocked:
            return self._none(ask.repo, NoMap("blocked"))
        return self._json(ask, self._start(ask, self._visitor(request), check == "1"))

    def _start(self, ask: Ask, visitor: str, check: bool) -> Status:
        """A check skips the visitor's limit, but only for a map that is saved and an hour old."""
        saved = self._store.find(ask) if check else None
        if saved is None:
            return self._jobs.ask(ask, visitor)
        if self._clock() - saved.checked <= _HOUR:
            return Status("ready", saved=saved)
        # The map's own names: every spelling of the package joins one free job.
        return self._jobs.ask(Ask(saved.repo, saved.package), visitor, check=True)

    def status(self, owner: str, name: str, package: str | None = Query(None)) -> Response:
        ask = _ask(owner, name, package)
        if ask.repo.key in self._blocked:
            return self._none(ask.repo, NoMap("blocked"))
        status = self._jobs.status(ask)
        if status is None:
            return JSONResponse({"error": "no job"}, status_code=404)
        return self._json(ask, status)

    def map_file(
        self, request: Request, owner: str, name: str, package: str | None = Query(None)
    ) -> Response:
        ask = _ask(owner, name, package)
        if ask.repo.key in self._blocked:
            return self._refused(ask.repo)
        saved = self._store.find(ask)
        if saved is None:
            return PlainTextResponse("no map", status_code=404)
        return self._file(request, saved)

    def _file(self, request: Request, saved: Saved) -> Response:
        # The time is in the tag: a rebake at the same commit, in a new format, must not get a 304.
        tag = f'"{saved.commit}-{int(saved.made)}"'
        headers = {"ETag": tag, "Cache-Control": "no-cache"}
        if _matches(request.headers.get("if-none-match"), tag):
            return Response(status_code=304, headers=headers)
        try:
            data = self._store.path(saved).read_bytes()
        except OSError:
            return PlainTextResponse("no map", status_code=404)
        headers["Content-Encoding"] = "gzip"
        return Response(data, media_type="application/json", headers=headers)

    def _refused(self, repo: Repo) -> Response:
        page = self._pages.no_map_page(repo, NoMap("blocked"))
        return HTMLResponse(page, status_code=403)

    def _none(self, repo: Repo, problem: NoMap) -> Response:
        return JSONResponse({"state": "none", "html": self._pages.no_map(repo, problem)})

    def _json(self, ask: Ask, status: Status) -> Response:
        if status.state == "ready" and status.saved is not None:
            address = _address(status.saved.repo, ask.package)
            return JSONResponse(
                {"state": "ready", "address": address, "commit": status.saved.commit}
            )
        if status.state == "none" and status.problem is not None:
            return self._none(ask.repo, status.problem)
        return JSONResponse({"state": status.state, "step": status.step, "files": status.files})

    def _visitor(self, request: Request) -> str:
        if self._visitor_header and request.headers.get(self._visitor_header):
            return request.headers[self._visitor_header]
        return request.client.host if request.client else ""


def _foreign(request: Request, own_host: str) -> bool:
    """A browser says when a page of another site sent the request; curl says nothing.

    Sec-Fetch-Site is believed first: it is right on every domain the service answers on."""
    site = request.headers.get("sec-fetch-site")
    if site is not None:
        return site not in ("same-origin", "none")
    origin = request.headers.get("origin")
    return origin is not None and _hostname(origin) != own_host.lower()


def _hostname(address: str) -> str | None:
    try:
        return urlsplit(address).hostname
    except ValueError:
        return None


def _ask(owner: str, name: str, package: str | None) -> Ask:
    repo = parse_repo(owner, name)
    if repo is None:
        raise _Missing("That is not a GitHub repo.")
    if package is not None and not is_package_path(package):
        raise _Missing("That is not a folder in a repo.")
    return Ask(repo, package)


def _address(repo: Repo, package: str | None) -> str:
    return f"/{repo}" + (f"?package={quote(package)}" if package is not None else "")


def _matches(header: str | None, tag: str) -> bool:
    tags = [tag.strip().removeprefix("W/") for tag in (header or "").split(",")]
    return tag in tags
