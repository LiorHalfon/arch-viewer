import json
import logging
from collections.abc import Callable, Iterator
from contextlib import closing

import httpx2
import pytest

import archview_hosted.github as github_module
from archview_hosted.github import Facts, GitHub
from archview_hosted.names import Repo
from archview_hosted.outcomes import NoMap

API = "https://api.github.com"
ARCHIVES = "https://codeload.github.com"
SHA = "a" * 40
TOKEN = "ghp_secret_token_value"
REPO = Repo("encode", "uvicorn")

Handler = Callable[[httpx2.Request], httpx2.Response]


def repo_json(**changes: object) -> dict[str, object]:
    data: dict[str, object] = {
        "full_name": "encode/uvicorn",
        "default_branch": "master",
        "private": False,
        "language": "Python",
    }
    return data | changes


class Site:
    """A fake GitHub that records every request it gets."""

    def __init__(self, handler: Handler):
        self.handler = handler
        self.requests: list[httpx2.Request] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        return self.handler(request)


def make(handler: Handler, token: str | None = None) -> tuple[GitHub, Site]:
    site = Site(handler)
    client = httpx2.Client(transport=httpx2.MockTransport(site))
    return GitHub(token, client=client), site


def normal(request: httpx2.Request) -> httpx2.Response:
    path = request.url.path
    if path == "/repos/encode/uvicorn":
        return httpx2.Response(200, json=repo_json())
    if path == "/repos/encode/uvicorn/commits/master":
        return httpx2.Response(200, text=SHA)
    return httpx2.Response(404)


def facts_of(handler: Handler, token: str | None = None) -> Facts:
    github, _ = make(handler, token)
    return github.facts(REPO)


def case_of(handler: Handler) -> str:
    with pytest.raises(NoMap) as caught:
        facts_of(handler)
    return caught.value.case


def test_facts_of_a_normal_repo():
    github, site = make(normal)

    assert github.facts(REPO) == Facts(REPO, SHA, "Python")
    first, second = site.requests
    assert first.url == f"{API}/repos/encode/uvicorn"
    assert second.url == f"{API}/repos/encode/uvicorn/commits/master"
    assert second.headers["accept"] == "application/vnd.github.sha"
    assert first.headers["user-agent"] == "archview-hosted"
    assert second.headers["user-agent"] == "archview-hosted"


def test_a_renamed_repo_gives_the_new_name():
    def handler(request: httpx2.Request) -> httpx2.Response:
        path = request.url.path
        if path == "/repos/old/name":
            return httpx2.Response(301, headers={"Location": "/repositories/123"})
        if path == "/repositories/123":
            return httpx2.Response(200, json=repo_json(full_name="new/home"))
        if path == "/repos/new/home/commits/master":
            return httpx2.Response(200, text=SHA)
        return httpx2.Response(404)

    github, _ = make(handler)

    assert github.facts(Repo("old", "name")).repo == Repo("new", "home")


def test_language_may_be_missing():
    handler = lambda r: (  # noqa: E731
        httpx2.Response(200, json=repo_json(language=None))
        if "commits" not in r.url.path
        else httpx2.Response(200, text=SHA)
    )

    assert facts_of(handler).language is None


@pytest.mark.parametrize("status", [404, 451])
def test_gone_or_blocked_is_not_found(status):
    assert case_of(lambda r: httpx2.Response(status)) == "not_found"


def test_a_private_repo_is_not_found():
    assert case_of(lambda r: httpx2.Response(200, json=repo_json(private=True))) == "not_found"


@pytest.mark.parametrize("status", [403, 429, 500, 503, 418, 204])
def test_other_statuses_are_github(status):
    assert case_of(lambda r: httpx2.Response(status)) == "github"


@pytest.mark.parametrize("error", [httpx2.ReadTimeout("slow"), httpx2.ConnectError("refused")])
def test_timeouts_and_refusals_are_github(error):
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise error

    assert case_of(handler) == "github"


def test_an_empty_repo_has_no_package():
    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("/commits/master"):
            return httpx2.Response(409)
        return normal(request)

    assert case_of(handler) == "no_package"


def test_the_commit_endpoint_maps_its_own_statuses():
    def handler(status: int) -> Handler:
        return lambda r: httpx2.Response(status) if "commits" in r.url.path else normal(r)

    for status, case in [(404, "not_found"), (451, "not_found"), (422, "github"), (500, "github")]:
        assert case_of(handler(status)) == case


@pytest.mark.parametrize(
    "body",
    [
        "not json at all",
        "[]",
        "null",
        {},
        repo_json(full_name=None),
        repo_json(full_name="no-slash"),
        repo_json(full_name="a/b/c"),
        repo_json(full_name="bad owner/x"),
        repo_json(full_name="x/.."),
        repo_json(default_branch=""),
        repo_json(default_branch=5),
        repo_json(private="no"),
        repo_json(language=7),
    ],
)
def test_an_answer_that_is_not_what_we_expect_is_github(body):
    def handler(request: httpx2.Request) -> httpx2.Response:
        if isinstance(body, str):
            return httpx2.Response(200, text=body)
        return httpx2.Response(200, json=body)

    assert case_of(handler) == "github"


@pytest.mark.parametrize("text", ["", "xyz", "A" * 40, "a" * 39, "a" * 41, SHA + "\n", "g" * 40])
def test_a_commit_that_is_not_a_hash_is_github(text):
    def handler(request: httpx2.Request) -> httpx2.Response:
        if "commits" in request.url.path:
            return httpx2.Response(200, text=text)
        return normal(request)

    assert case_of(handler) == "github"


def test_a_branch_named_with_odd_characters_is_encoded():
    branch = "feature/a b?c"

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/repos/encode/uvicorn":
            return httpx2.Response(200, json=repo_json(default_branch=branch))
        return httpx2.Response(200, text=SHA)

    github, site = make(handler)
    github.facts(REPO)

    raw = site.requests[1].url.raw_path
    assert raw == b"/repos/encode/uvicorn/commits/feature%2Fa%20b%3Fc"


def test_a_huge_answer_is_github(monkeypatch):
    monkeypatch.setattr(github_module, "_MAX_ANSWER", 50)

    assert case_of(lambda r: httpx2.Response(200, text="x" * 500)) == "github"


# Redirects


def test_a_redirect_to_another_host_is_never_followed():
    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.host == "evil.example":
            raise AssertionError("must not be requested")
        return httpx2.Response(302, headers={"Location": "https://evil.example/x"})

    github, site = make(handler, TOKEN)

    with pytest.raises(NoMap) as caught:
        github.facts(REPO)
    assert caught.value.case == "github"
    assert [r.url.host for r in site.requests] == ["api.github.com"]


@pytest.mark.parametrize(
    "location",
    [
        "http://api.github.com/x",  # another scheme
        "https://api.github.com:8443/x",  # another port
        "https://api.github.com.evil.example/x",
        "//evil.example/x",
        "https://user:pw@api.github.com/x",  # a login in the address
        "https://api.github.com:0/x",  # port 0 is not the default port
        "https://api.github.com:99999/x",  # a port that is not one
        "",
    ],
)
def test_a_redirect_must_keep_scheme_host_and_port(location):
    headers = {"Location": location} if location else {}

    assert case_of(lambda r: httpx2.Response(302, headers=headers)) == "github"


def test_a_redirect_without_location_is_github():
    assert case_of(lambda r: httpx2.Response(301)) == "github"


def test_three_redirects_are_followed_and_a_fourth_is_not():
    def hops(count: int) -> Handler:
        def handler(request: httpx2.Request) -> httpx2.Response:
            step = int(request.url.params.get("n", "0"))
            if request.url.path == "/repos/encode/uvicorn" and step < count:
                return httpx2.Response(
                    302, headers={"Location": f"/repos/encode/uvicorn?n={step + 1}"}
                )
            return normal(request)

        return handler

    assert facts_of(hops(3)).commit == SHA
    assert case_of(hops(4)) == "github"


def test_the_token_goes_to_api_and_is_not_a_client_default():
    github, site = make(normal, TOKEN)
    github.facts(REPO)

    assert [r.headers["authorization"] for r in site.requests] == [f"Bearer {TOKEN}"] * 2


def test_no_token_means_no_authorization_header():
    github, site = make(normal)
    github.facts(REPO)

    assert all("authorization" not in r.headers for r in site.requests)


def test_the_archive_request_carries_no_token():
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, stream=Body([b"data"]))

    github, site = make(handler, TOKEN)
    assert b"".join(github.archive(Facts(REPO, SHA, None))) == b"data"

    (request,) = site.requests
    assert request.url == f"{ARCHIVES}/encode/uvicorn/tar.gz/{SHA}"
    assert "authorization" not in request.headers
    assert request.headers["user-agent"] == "archview-hosted"


def test_a_redirect_from_api_to_archives_drops_the_token():
    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.host == "api.github.com":
            return httpx2.Response(
                302, headers={"Location": f"{ARCHIVES}/encode/uvicorn/tar.gz/{SHA}"}
            )
        return httpx2.Response(200, text='{"x": 1}')

    github, site = make(handler, TOKEN)
    with pytest.raises(NoMap):
        github.facts(REPO)  # the body is not a repo, but both hops happened

    first, second = site.requests
    assert first.headers["authorization"] == f"Bearer {TOKEN}"
    assert second.url.host == "codeload.github.com"
    assert "authorization" not in second.headers


def test_a_redirect_from_archives_back_to_api_gets_the_token_again():
    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.host == "codeload.github.com":
            return httpx2.Response(302, headers={"Location": f"{API}/somewhere"})
        return httpx2.Response(200, stream=Body([b"x"]))

    github, site = make(handler, TOKEN)
    list(github.archive(Facts(REPO, SHA, None)))

    first, second = site.requests
    assert "authorization" not in first.headers
    assert second.headers["authorization"] == f"Bearer {TOKEN}"


def test_a_client_that_follows_redirects_by_default_still_does_not():
    site = Site(lambda r: httpx2.Response(302, headers={"Location": "https://evil.example/x"}))
    client = httpx2.Client(transport=httpx2.MockTransport(site), follow_redirects=True)

    with pytest.raises(NoMap):
        GitHub(TOKEN, client=client).facts(REPO)

    assert [r.url.host for r in site.requests] == ["api.github.com"]


def test_every_request_has_the_explicit_timeout():
    seen: list[dict[str, object]] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request.extensions["timeout"])
        return normal(request)

    github, _ = make(handler)
    github.facts(REPO)

    expected = github_module.TIMEOUT
    assert (
        seen == [{"connect": expected, "read": expected, "write": expected, "pool": expected}] * 2
    )


def test_the_client_we_make_ignores_the_environment_and_redirects():
    client = GitHub()._client

    assert client.follow_redirects is False
    assert client.trust_env is False


# The archive


class Body(httpx2.SyncByteStream):
    def __init__(self, chunks: list[bytes]):
        self.chunks = chunks
        self.sent = 0
        self.closed = False

    def __iter__(self) -> Iterator[bytes]:
        for chunk in self.chunks:
            self.sent += 1
            yield chunk

    def close(self) -> None:
        self.closed = True


def serving(body: Body, status: int = 200) -> GitHub:
    return make(lambda r: httpx2.Response(status, stream=body))[0]


def test_archive_streams_the_bytes_as_they_come():
    body = Body([b"abc", b"def"])

    assert list(serving(body).archive(Facts(REPO, SHA, None))) == [b"abc", b"def"]
    assert body.closed


def test_archive_does_not_decode_the_content():
    raw = b"\x1f\x8b not really gzip"

    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, headers={"Content-Encoding": "gzip"}, stream=Body([raw]))

    github, _ = make(handler)

    assert b"".join(github.archive(Facts(REPO, SHA, None))) == raw


def test_archive_stops_past_the_limit_before_reading_everything(monkeypatch):
    monkeypatch.setattr(github_module, "MAX_ARCHIVE", 100)
    body = Body([b"x" * 60] * 10)

    with pytest.raises(NoMap) as caught:
        list(serving(body).archive(Facts(REPO, SHA, None)))

    assert (caught.value.case, caught.value.limit) == ("too_large", "archive")
    assert body.sent == 2
    assert body.closed


def test_archive_exactly_at_the_limit_is_fine(monkeypatch):
    monkeypatch.setattr(github_module, "MAX_ARCHIVE", 100)
    body = Body([b"x" * 50] * 2)

    assert len(b"".join(serving(body).archive(Facts(REPO, SHA, None)))) == 100


def test_the_limit_is_150_million_bytes():
    assert github_module.MAX_ARCHIVE == 150_000_000


def test_archive_closes_the_response_when_the_caller_stops_early():
    body = Body([b"a", b"b", b"c"])
    chunks = serving(body).archive(Facts(REPO, SHA, None))

    assert next(chunks) == b"a"
    chunks.close()

    assert body.closed
    assert body.sent == 1


@pytest.mark.parametrize("status", [404, 403, 500, 204, 429])
def test_archive_other_than_200_is_github(status):
    body = Body([b"x"])
    with pytest.raises(NoMap) as caught:
        list(serving(body, status).archive(Facts(REPO, SHA, None)))

    assert caught.value.case == "github"
    assert body.closed


def test_archive_network_error_halfway_is_github():
    class Breaking(Body):
        def __iter__(self) -> Iterator[bytes]:
            yield b"first"
            raise httpx2.ReadError("reset")

    body = Breaking([])
    chunks = serving(body).archive(Facts(REPO, SHA, None))

    assert next(chunks) == b"first"
    with pytest.raises(NoMap) as caught:
        next(chunks)
    assert caught.value.case == "github"
    assert body.closed


def test_archive_timeout_is_github():
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectTimeout("slow")

    github, _ = make(handler)
    with pytest.raises(NoMap) as caught:
        list(github.archive(Facts(REPO, SHA, None)))
    assert caught.value.case == "github"


def test_archive_redirect_to_another_host_is_github():
    github, site = make(
        lambda r: httpx2.Response(302, headers={"Location": "https://evil.example/"})
    )

    with pytest.raises(NoMap):
        list(github.archive(Facts(REPO, SHA, None)))
    assert len(site.requests) == 1


# Secrets


def test_the_token_is_in_no_log_exception_or_repr(caplog):
    caplog.set_level(logging.DEBUG)

    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(302, headers={"Location": "https://evil.example/secret-path"})

    github, _ = make(handler, TOKEN)
    with pytest.raises(NoMap) as caught:
        github.facts(REPO)

    assert TOKEN not in repr(github) + str(caught.value) + repr(caught.value)
    assert TOKEN not in caplog.text
    assert "evil.example" not in caplog.text
    assert "secret-path" not in caplog.text


def test_a_failure_logs_one_warning_with_the_kind_and_status(caplog):
    caplog.set_level(logging.WARNING)

    with pytest.raises(NoMap):
        facts_of(lambda r: httpx2.Response(503, text="body text from github"))

    (record,) = caplog.records
    assert "503" in record.getMessage()
    assert "body text" not in caplog.text


def test_a_timeout_logs_the_exception_type_only(caplog):
    caplog.set_level(logging.WARNING)

    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ReadTimeout(f"timed out with {TOKEN}")

    with pytest.raises(NoMap):
        facts_of(handler, TOKEN)

    assert "ReadTimeout" in caplog.text
    assert TOKEN not in caplog.text


def test_archive_asks_for_no_content_encoding():
    github, site = make(lambda r: httpx2.Response(200, stream=Body([b"x"])))
    list(github.archive(Facts(REPO, SHA, None)))

    assert site.requests[0].headers["accept-encoding"] == "identity"


def test_a_kept_exception_does_not_keep_the_response_open_with_closing():
    body = Body([b"a", b"b"])
    kept: list[BaseException] = []
    try:
        with closing(serving(body).archive(Facts(REPO, SHA, None))) as chunks:
            next(chunks)
            raise RuntimeError("unpack failed")
    except RuntimeError as error:
        kept.append(error)  # its traceback still holds the generator

    assert kept
    assert body.closed


@pytest.mark.parametrize("field", ["default_branch", "language"])
def test_text_that_cannot_be_encoded_is_github(field):
    def handler(request: httpx2.Request) -> httpx2.Response:
        if "commits" in request.url.path:
            return httpx2.Response(200, text=SHA)
        raw = json.dumps(repo_json(**{field: "\ud800"})).encode("ascii")
        return httpx2.Response(200, content=raw)

    assert case_of(handler) == "github"


@pytest.mark.parametrize("token", ["caf\u00e9", "has space", "line\nbreak", "tab\tx", ""])
def test_a_token_that_cannot_be_a_header_is_refused_without_showing_it(token):
    if token == "":
        assert GitHub(token)._token == ""  # an empty token means none
        return
    with pytest.raises(ValueError) as caught:
        GitHub(token)

    assert token not in str(caught.value) + repr(caught.value)


@pytest.mark.parametrize(
    "kwargs", [{"api": "api.github.com"}, {"archives": "//codeload.github.com"}]
)
def test_an_address_without_a_scheme_or_host_is_refused(kwargs):
    with pytest.raises(ValueError):
        GitHub(**kwargs)


def test_port_zero_is_not_the_default_port():
    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.port is None:
            return httpx2.Response(302, headers={"Location": "https://api.github.com:0/x"})
        return httpx2.Response(200, json=repo_json())

    github, site = make(handler)
    with pytest.raises(NoMap):
        github.facts(REPO)

    assert len(site.requests) == 1
