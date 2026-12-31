"""Every page of the hosted viewer: its HTML and its wording."""

import html
import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from importlib import resources
from string import Template
from urllib.parse import quote, urlencode, urlsplit

from archkeep.server.snapshot import page as viewer_page
from archkeep_hosted.names import Ask, Repo, parse_repo
from archkeep_hosted.outcomes import Limit, NoMap
from archkeep_hosted.store import Saved

INSTALL = "uvx archkeep ."
ISSUES = "https://github.com/LiorHalfon/archkeep/issues/new"
HOME_TITLE = "archkeep: keep the architecture"
HOME_SAID = (
    "AI agents can't quietly break your architecture. See your code as a map of its parts and "
    "their imports, write down which part may import which, and fail the change that breaks a rule."
)
# The viewer's own icon. Its page already links it, so only the site's pages add ICON.
ICON = '<link rel="icon" href="/-/ui/icon.svg" type="image/svg+xml">'
MARK = '<img src="/-/ui/icon.svg" alt="" width="22" height="22">'
# Cloudflare's visit counter (ADR 0053). Its docs ask for type="module", and give no fixed version
# to pin with `integrity`. Moving inside a map is not a new visit, hence "spa": false.
BEACON = "https://static.cloudflareinsights.com/beacon.min.js"
PRIVACY = (
    '<p class="foot" id="privacy">Cloudflare Web Analytics counts visits to this page and to '
    "finished maps, without cookies. It is never told the name of a repo that has no map here. "
    "Our host, Railway, keeps a log of requests and their addresses for 7 days.</p>"
)
RETRY = '<button type="button" class="retry">Retry</button>'
# Each limit, in words. A test ties every number here to the constant that enforces it.
LIMIT_WORDS: dict[Limit, str] = {
    "files": "more than 10,000 Python files",
    "folders": "more than 10,000 folders of Python",
    "total": "more than 100 MB of Python",
    "expanded": "an archive that unpacks to more than 2 GB",
    "archive": "a download of more than 150 MB",
    "map": "a map of more than 10 MB",
}


@dataclass(frozen=True, slots=True)
class HomeRepo:
    repo: Repo
    caption: str


def _site_text(name: str) -> str:
    return (resources.files("archkeep_hosted") / "site" / name).read_text("utf-8")


def read_home() -> tuple[HomeRepo, ...]:
    text = _site_text("home.json")
    found = []
    for item in json.loads(text):
        owner, _, name = item["repo"].partition("/")
        repo = parse_repo(owner, name)
        if repo is None:
            raise ValueError(f"home.json names {item['repo']}, which is not a repo")
        found.append(HomeRepo(repo, item["caption"]))
    return tuple(found)


def _e(text: object) -> str:
    return html.escape(str(text))


def _count(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def _package_href(repo: Repo, package: str) -> str:
    return f"/{repo}?package={quote(package, safe='/')}"


def _issue(template: str, **fields: str) -> str:
    return f"{ISSUES}?{urlencode({'template': template, **fields}, quote_via=quote)}"


def _link(href: str, text: str) -> str:
    return f'<a href="{_e(href)}">{_e(text)}</a>'


def _install() -> str:
    return f'<p class="install">Run archkeep on your own machine: <code>{_e(INSTALL)}</code></p>'


def _private() -> str:
    return (
        f'<p class="install">Run archkeep locally on private code: <code>{_e(INSTALL)}</code></p>'
        '<p class="muted">Nothing leaves your machine.</p>'
    )


def _search(filled: str = "") -> str:
    return (
        '<form method="get" action="/-/go" class="search">'
        '<input name="repo" type="text" required autocomplete="off" spellcheck="false" '
        'placeholder="owner/repo or a GitHub address" aria-label="A GitHub repo" '
        f'value="{_e(filled)}">'
        '<button type="submit">Draw</button></form>'
    )


def _next(inner: str) -> str:
    return f'<div class="next">{inner}</div>' if inner else ""


def _too_large(repo: Repo, problem: NoMap) -> tuple[str, str]:
    base = "This repo is over the limit for the hosted viewer"
    words = LIMIT_WORDS.get(problem.limit) if problem.limit else None
    return (f"{base} ({words})." if words else f"{base}."), _install()


def _language(repo: Repo, problem: NoMap) -> tuple[str, str]:
    language = problem.language or "another language"
    said = f"archkeep reads Python and TypeScript, and this repo is mostly {language}."
    href = _issue(
        "idea.yml",
        title=f"Ask for {language}",
        problem=f"I would like archkeep to read {language}. The repo I tried is {repo}.",
    )
    return said, f"<p>{_link(href, f'Ask for {language}')}</p>"


def _no_package(repo: Repo, problem: NoMap) -> tuple[str, str]:
    href = _issue(
        "idea.yml",
        title=f"No Python package found in {repo}",
        problem=f"The hosted viewer found no Python package in {repo}.",
    )
    return "No Python package in this repo.", f"<p>{_link(href, 'Tell us about it')}</p>"


def _single_file(repo: Repo, problem: NoMap) -> tuple[str, str]:
    said = "This package is a single file, so there is no map to draw."
    return said, _package_list(repo, problem.packages, "Other packages in this repo:")


def _choose(repo: Repo, problem: NoMap) -> tuple[str, str]:
    said = "This repo has several packages. Pick the one to draw."
    return said, _package_list(repo, problem.packages, "")


def _package_list(repo: Repo, packages: Sequence[str], lead: str) -> str:
    if not packages:
        return ""
    items = "".join(f"<li>{_link(_package_href(repo, p), p)}</li>" for p in packages)
    return (f"<p>{_e(lead)}</p>" if lead else "") + f'<ul class="packages">{items}</ul>'


def _failed(repo: Repo, problem: NoMap) -> tuple[str, str]:
    at = f" at {problem.commit}" if problem.commit else ""
    href = _issue(
        "bug.yml",
        title=f"The hosted viewer could not read {repo}",
        what=f"archkeep could not read {repo}{at}.",
    )
    return "archkeep could not read this repo.", f"<p>{_link(href, 'Report it')}</p>"


def _hourly(repo: Repo, problem: NoMap) -> tuple[str, str]:
    # The count is by address, so a whole office can share it: "your network", not "you".
    wait = "1 minute" if problem.minutes == 1 else f"{problem.minutes} minutes"
    said = f"Your network has reached the hourly limit for new maps. Try again in {wait}."
    return said, RETRY


def _fixed(said: str, step: str) -> Callable[[Repo, NoMap], tuple[str, str]]:
    return lambda repo, problem: (said, step)


_CASES: dict[str, Callable[[Repo, NoMap], tuple[str, str]]] = {
    "not_found": lambda repo, problem: (f"GitHub has no public repo called {repo}.", _private()),
    "typescript": _fixed("TypeScript works in archkeep today, but not here yet.", _install()),
    "language": _language,
    "no_package": _no_package,
    "single_file": _single_file,
    "too_large": _too_large,
    "failed": _failed,
    "busy": _fixed("Many repos are being read right now. Try again in a minute.", RETRY),
    "hourly": _hourly,
    "github": _fixed("GitHub is not answering right now.", RETRY),
    "blocked": _fixed("This repo's owner asked for it not to be shown.", ""),
    "choose": _choose,
}


def _beacon(token: str | None) -> str:
    if token is None:
        return ""
    facts = _e(json.dumps({"token": token, "spa": False}))
    return f'\n  <script type="module" src="{BEACON}" data-cf-beacon="{facts}"></script>'


def _head(title: str, extra: str = "") -> str:
    return f'<title>{_e(title)}</title>\n  <link rel="stylesheet" href="/-/site/site.css">' + extra


class Pages:
    """With an `analytics` token, the home page and the saved maps carry the visit counter.

    No other page does: its address may hold the name of a private repo."""

    def __init__(self, address: str, home: Sequence[HomeRepo], analytics: str | None = None):
        self._address = address
        self._home = tuple(home)
        self._beacon = _beacon(analytics)
        self._landing = Template(_site_text("home.html"))

    @property
    def counted(self) -> bool:
        return bool(self._beacon)

    def home(self, filled: str = "", message: str = "") -> str:
        host = urlsplit(self._address).netloc or self._address
        shown = f'<p class="message" role="alert">{_e(message)}</p>' if message else ""
        body = self._landing.substitute(
            host=_e(host),
            message=shown,
            search=_search(filled),
            repos=self._repos(),
            install=_e(INSTALL),
            privacy=PRIVACY if self.counted else "",
            footer=_footer(),
        )
        beacon = "" if filled or message else self._beacon
        head = _head(HOME_TITLE, _tags(self._home_tags()) + beacon)
        return _document(f"{head}\n  {ICON}", f'<body class="site home">{body}</body>')

    def _home_tags(self) -> list[tuple[str, str, str]]:
        return [
            ("name", "description", HOME_SAID),
            *_card(HOME_TITLE, HOME_SAID, f"{self._address}/", self._address),
        ]

    def _repos(self) -> str:
        items = "".join(
            f'<li><a href="/{_e(h.repo)}"><span class="name">{_e(h.repo)}</span>'
            f'<span class="muted">{_e(h.caption)}</span></a></li>'
            for h in self._home
        )
        return f'<ul class="repos">{items}</ul>'

    def waiting(self, ask: Ask) -> str:
        repo = _e(ask.repo)
        package = _e(ask.package or "")
        body = (
            f'<div id="waiting" data-repo="{repo}" data-package="{package}">'
            f"<h1>Reading the imports of {repo}</h1>"
            '<div id="waiting-message" role="status"></div>'
            '<ol class="steps" id="steps"><li>Found the repo</li><li>Downloaded</li>'
            "<li>Drawing</li></ol>"
            "<noscript><p>This page needs scripts to show its progress. "
            "Reload it in a minute to see the map.</p></noscript></div>"
            '<p class="foot">archkeep reads the code. It never runs it.</p>'
        )
        script = '\n  <script type="module" src="/-/site/waiting.js"></script>'
        return self._shell(f"Reading {ask.repo}", body, script)

    def viewer(self, saved: Saved) -> str:
        repo = saved.repo
        title = (
            f"{repo}: {_count(saved.boxes, 'part', 'parts')}, "
            f"{_count(saved.dependencies, 'dependency', 'dependencies')}"
        )
        said = f"Architecture map of {repo}, drawn from its imports by archkeep."
        facts = {
            "repo": str(repo),
            "package": saved.package,
            "commit": saved.commit,
            "made": saved.made,
            "checked": saved.checked,
            "packages": list(saved.packages),
        }
        head = _head(title, self._sharing(title, said, repo, facts))
        head += '\n  <script type="module" src="/-/site/site.js"></script>' + self._beacon
        return viewer_page(head, ui="/-/ui/", snapshot=_e(_map_address(saved)))

    def _sharing(self, title: str, said: str, repo: Repo, facts: dict[str, object]) -> str:
        pairs = [
            ("name", "description", said),
            *_card(title, said, f"{self._address}/{repo}", self._address),
            ("name", "archkeep-hosted", json.dumps(facts, separators=(",", ":"))),
        ]
        return _tags(pairs)

    def no_map(self, repo: Repo, problem: NoMap) -> str:
        said, step = _CASES[problem.case](repo, problem)
        return f'<h1>{_e(repo)}</h1><p class="said">{_e(said)}</p>{_next(step)}{_search()}'

    def no_map_page(self, repo: Repo, problem: NoMap) -> str:
        return self._shell(f"{repo}: no map", self.no_map(repo, problem) + _foot())

    def about(self, repo: Repo) -> str:
        badge = f"[![archkeep map]({self._address}/-/site/badge.svg)]({self._address}/{repo})"
        feedback = _issue("idea.yml", title=f"About the map of {repo}")
        return (
            f"<p>This map shows the packages and modules of {_e(repo)} and which of them "
            "import which, drawn from the code's imports. archkeep reads the code. It never "
            "runs it.</p>"
            f"<p>{_link(feedback, 'Tell us what would make it better')}</p>"
            "<p>Add this badge to your README:</p>"
            f"<pre>{_e(badge)}</pre>"
        )

    def _shell(self, title: str, body: str, extra: str = "") -> str:
        return _document(
            f"{_head(title)}\n  {ICON}{extra}",
            f'<body class="site"><main class="site-main">'
            f'<a class="site-brand" href="/">{MARK}archkeep</a>'
            f"{body}{_footer()}</main></body>",
        )


def _document(head: str, body: str) -> str:
    return (
        '<!doctype html>\n<html lang="en">\n<head>\n  <meta charset="utf-8">\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"  {head}\n</head>\n{body}\n</html>\n"
    )


def _card(title: str, said: str, url: str, address: str) -> list[tuple[str, str, str]]:
    """The tags a shared link's preview is made from."""
    return [
        ("property", "og:title", title),
        ("property", "og:description", said),
        ("property", "og:type", "website"),
        ("property", "og:url", url),
        ("property", "og:image", f"{address}/-/site/preview.png"),
        ("property", "og:image:width", "1200"),
        ("property", "og:image:height", "630"),
        ("name", "twitter:card", "summary_large_image"),
    ]


def _tags(pairs: Sequence[tuple[str, str, str]]) -> str:
    return "".join(f'\n  <meta {k}="{_e(n)}" content="{_e(v)}">' for k, n, v in pairs)


def _footer() -> str:
    """The two next steps every page gives: run archkeep on your own code, and send feedback."""
    feedback = _issue("idea.yml", title="Feedback on archkeep")
    return (
        '<footer class="site-footer">'
        f'<div class="install"><p>Run archkeep on your own code: <code>{_e(INSTALL)}</code></p>'
        '<p class="muted">The same view for private code. Nothing leaves your machine.</p></div>'
        f"<p>{_link(feedback, 'Send feedback')}</p></footer>"
    )


def _foot() -> str:
    return '<p class="foot">archkeep reads the code. It never runs it.</p>'


def _map_address(saved: Saved) -> str:
    return f"/-/map/{saved.repo}?package={quote(saved.package, safe='/')}"
