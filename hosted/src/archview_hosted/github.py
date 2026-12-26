"""Repo facts, the newest commit and the archive. The only part that knows GitHub.

The repo's owner chooses its name, its branch names and its contents, so every answer is
checked before it is used. The token is a secret: it goes to `api` only, per request.
"""

import json
import logging
import re
from collections.abc import Generator, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, TypeGuard
from urllib.parse import quote, urljoin, urlsplit

import httpx2

from archview_hosted.names import Repo, parse_repo
from archview_hosted.outcomes import Case, NoMap

log = logging.getLogger(__name__)

TIMEOUT = 30.0
MAX_ARCHIVE = 150_000_000
_MAX_ANSWER = 1_000_000  # the repo's JSON is a few KB; this only stops a flood
_MAX_REDIRECTS = 3
_REDIRECTS = (301, 302, 303, 307, 308)
_DEFAULT_PORTS = {"https": 443, "http": 80}
_COMMIT = re.compile(r"[0-9a-f]{40}")
_USER_AGENT = "archview-hosted"


@dataclass(frozen=True, slots=True)
class Facts:
    repo: Repo  # the name GitHub reports
    commit: str  # newest on the default branch
    language: str | None


def _origin(url: str) -> tuple[str, str, int] | None:
    """Scheme, host and port of an address, or None when it has no host or carries a login."""
    parts = urlsplit(url)
    if (
        parts.username is not None
        or parts.password is not None
        or not parts.hostname
        or parts.scheme not in _DEFAULT_PORTS
    ):
        return None
    port = _DEFAULT_PORTS[parts.scheme] if parts.port is None else parts.port
    return parts.scheme, parts.hostname.lower(), port


class GitHub:
    """Safe to share between threads: our own state never changes after construction.

    The client keeps cookies, as any client does; none of them reaches another host.
    """

    def __init__(
        self,
        token: str | None = None,
        *,
        api: str = "https://api.github.com",
        archives: str = "https://codeload.github.com",
        client: httpx2.Client | None = None,
    ):
        if token and not (token.isascii() and token.isprintable() and " " not in token):
            raise ValueError("the token is not usable in a header")  # never show it
        self._token = token
        self._api = api.rstrip("/")
        self._archives = archives.rstrip("/")
        # Without the environment the library reads no .netrc and no proxy settings, which
        # could add credentials to a request to the archive host.
        self._client = client or httpx2.Client(
            trust_env=False, follow_redirects=False, timeout=TIMEOUT
        )
        origins = {_origin(self._api), _origin(self._archives)}
        if None in origins:
            raise ValueError("api and archives need a scheme and a host")
        self._allowed = origins

    def facts(self, repo: Repo) -> Facts:
        """What GitHub says about a public repo, or NoMap."""
        data = self._json("repo", f"{self._api}/repos/{repo}", {404: "not_found", 451: "not_found"})
        found, branch, language = _public_repo(data)
        return Facts(found, self._commit(found, branch), language)

    def archive(self, facts: Facts) -> Generator[bytes]:
        """The repo's archive as it comes over the wire, still gzipped.

        Stops with `too_large` once it passes the limit. The caller must close it, with
        `contextlib.closing`: a kept exception keeps the generator, and so the response, alive.
        """
        url = f"{self._archives}/{facts.repo}/tar.gz/{facts.commit}"
        with self._open("archive", url, None, "identity") as response:
            if response.status_code != 200:
                raise _fail("archive", response.status_code)
            size = 0
            for chunk in response.iter_raw():
                size += len(chunk)
                if size > MAX_ARCHIVE:
                    raise NoMap("too_large", limit="archive")
                yield chunk

    def _commit(self, repo: Repo, branch: str) -> str:
        url = f"{self._api}/repos/{repo}/commits/{quote(branch, safe='')}"
        body = self._answer(
            "commit",
            url,
            "application/vnd.github.sha",
            {404: "not_found", 451: "not_found", 409: "no_package"},
        )
        text = body.decode("ascii", errors="replace")
        if not _COMMIT.fullmatch(text):
            raise _fail("commit", "shape")
        return text

    def _json(self, kind: str, url: str, statuses: dict[int, Case]) -> Any:
        body = self._answer(kind, url, "application/vnd.github+json", statuses)
        try:
            return json.loads(body)
        except (ValueError, RecursionError):
            raise _fail(kind, "json") from None

    def _answer(self, kind: str, url: str, accept: str | None, statuses: dict[int, Case]) -> bytes:
        """The body of a 200 answer, or NoMap as `statuses` says."""
        with self._open(kind, url, accept) as response:
            if response.status_code != 200:
                if response.status_code in statuses:
                    raise NoMap(statuses[response.status_code])
                raise _fail(kind, response.status_code)
            body = b""
            for chunk in response.iter_bytes():
                body += chunk
                if len(body) > _MAX_ANSWER:
                    raise _fail(kind, "size")
            return body

    @contextmanager
    def _open(
        self, kind: str, url: str, accept: str | None, encoding: str | None = None
    ) -> Iterator[httpx2.Response]:
        """A streamed response, after redirects followed by hand. Errors become NoMap."""
        current = url
        try:
            for _ in range(_MAX_REDIRECTS + 1):
                with self._client.stream(
                    "GET",
                    current,
                    headers=self._headers(current, accept, encoding),
                    auth=None,
                    follow_redirects=False,
                    timeout=TIMEOUT,
                ) as response:
                    if response.status_code not in _REDIRECTS:
                        yield response
                        return
                    current = self._next(kind, current, response)
        except (httpx2.HTTPError, httpx2.InvalidURL) as error:
            raise _fail(kind, type(error).__name__) from None
        raise _fail(kind, "redirects")

    def _next(self, kind: str, current: str, response: httpx2.Response) -> str:
        location = response.headers.get("location")
        if not location:
            raise _fail(kind, "redirect")
        try:
            target = urljoin(current, location)
            allowed = _origin(target) in self._allowed
        except ValueError:
            allowed = False
        if not allowed:
            raise _fail(kind, "redirect")
        return target

    def _headers(self, url: str, accept: str | None, encoding: str | None) -> dict[str, str]:
        headers = {"User-Agent": _USER_AGENT}
        if accept:
            headers["Accept"] = accept
        if encoding:  # raw bytes are read, so no encoding may be offered that is not undone
            headers["Accept-Encoding"] = encoding
        if self._token and _origin(url) == _origin(self._api):
            headers["Authorization"] = f"Bearer {self._token}"
        return headers


def _public_repo(data: Any) -> tuple[Repo, str, str | None]:
    """The name, default branch and language of a repo answer, each checked, or NoMap: a
    private repo is not found, and an answer of any other shape is GitHub's failure."""
    if not isinstance(data, dict):
        raise _fail("repo", "shape")
    found, branch, language = _repo_of(data), data.get("default_branch"), data.get("language")
    private = data.get("private")
    if (
        found is None
        or not _branch(branch)
        or not _language(language)
        or not isinstance(private, bool)
    ):
        raise _fail("repo", "shape")
    if private:
        raise NoMap("not_found")
    return found, branch, language


def _branch(value: object) -> TypeGuard[str]:
    return isinstance(value, str) and bool(value) and _encodable(value)


def _language(value: object) -> TypeGuard[str | None]:
    return value is None or (isinstance(value, str) and _encodable(value))


def _repo_of(data: dict[str, Any]) -> Repo | None:
    """The repo named by `full_name`, or None when it is not an owner and a valid name."""
    full_name = data.get("full_name")
    if not isinstance(full_name, str):
        return None
    owner, slash, name = full_name.partition("/")
    return parse_repo(owner, name) if slash and "/" not in name else None


def _encodable(text: str) -> bool:
    """Text that can be sent on: a lone surrogate from a JSON escape cannot be encoded."""
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _fail(kind: str, what: int | str) -> NoMap:
    """NoMap("github"), with one warning that holds no address and no text from the answer."""
    log.warning("GitHub %s call failed: %s", kind, what)
    return NoMap("github")
