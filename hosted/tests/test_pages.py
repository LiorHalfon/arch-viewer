import html
import json
import re
import subprocess
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from typing import ClassVar
from urllib.parse import unquote

import pytest

from archkeep_hosted import pages
from archkeep_hosted.bake import MAX_MAP
from archkeep_hosted.github import MAX_ARCHIVE
from archkeep_hosted.names import Ask, Repo
from archkeep_hosted.outcomes import NoMap
from archkeep_hosted.pages import HomeRepo, Pages, read_home
from archkeep_hosted.store import FORMAT, Saved
from archkeep_hosted.unpack import DEFAULT_LIMITS

ADDRESS = "https://maps.example"
REPO = Repo("encode", "uvicorn")
SITE = Path(pages.__file__).parent / "site"
ISSUES = "https://github.com/LiorHalfon/archkeep/issues/new"
VIDEO = ("demo.mp4", "demo-poster.jpg")
PICTURES = [f"home-{n}-{t}.png" for n in ("map", "rule", "plan") for t in ("light", "dark")]


def make() -> Pages:
    return Pages(ADDRESS, (HomeRepo(Repo("pallets", "flask"), "web framework"),))


def saved(**changes: object) -> Saved:
    fields: dict[str, object] = {
        "repo": Repo("fastapi", "fastapi"),
        "package": "fastapi",
        "commit": "3f2c1ab" + "0" * 33,
        "archkeep": "0.9",
        "format": FORMAT,
        "made": 1000.0,
        "checked": 2000.0,
        "boxes": 27,
        "dependencies": 69,
        "packages": ("fastapi", "docs/x"),
    }
    return Saved(**(fields | changes))  # type: ignore[arg-type]


class Tags(HTMLParser):
    """Every tag of a page, to see that it is well formed and what its meta tags say."""

    VOID: ClassVar[set[str]] = {"meta", "link", "input", "br", "img", "hr", "source"}

    def __init__(self) -> None:
        super().__init__()
        self.stack: list[str] = []
        self.metas: list[dict[str, str | None]] = []
        self.links: list[dict[str, str | None]] = []
        self.bad = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "meta":
            self.metas.append(dict(attrs))
        if tag == "a" or tag == "link":
            self.links.append(dict(attrs))
        if tag not in self.VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag in self.VOID:
            return
        if not self.stack or self.stack.pop() != tag:
            self.bad = True


def parse(text: str) -> Tags:
    tags = Tags()
    tags.feed(text)
    assert not tags.bad and not tags.stack
    return tags


def meta(text: str, key: str) -> str | None:
    for item in parse(text).metas:
        if key in (item.get("name"), item.get("property")):
            return item.get("content")
    return None


def hrefs(text: str) -> list[str]:
    return [item["href"] or "" for item in parse(text).links if "href" in item]


# --- the home page ---


def test_home_has_a_search_box_the_domain_sentence_and_the_repos() -> None:
    text = make().home()
    assert '<form method="get" action="/-/go"' in text
    assert 'name="repo"' in text
    assert "github.com" in text and "maps.example" in text
    assert "/pallets/flask" in hrefs(text)
    assert "web framework" in text
    parse(text)


def test_home_fills_the_box_and_shows_a_message_escaped() -> None:
    text = make().home(filled='"><b>x</b>', message="<i>no</i>")
    assert "<b>x</b>" not in text and "<i>no</i>" not in text
    assert html.escape('"><b>x</b>') in text
    assert html.escape("<i>no</i>") in text


def test_home_uses_both_themes_and_the_shared_stylesheet() -> None:
    text = make().home()
    assert "/-/site/site.css" in hrefs(text)
    css = (SITE / "site.css").read_text()
    assert "prefers-color-scheme: dark" in css and "--bg" in css


def test_the_sites_pages_show_the_viewers_icon() -> None:
    text = make().home()
    assert "/-/ui/icon.svg" in hrefs(text)
    assert '<img src="/-/ui/icon.svg" alt=""' in text


def test_home_shows_every_picture_in_both_themes() -> None:
    text = make().home()
    for name in PICTURES:
        assert f'"/-/site/{name}"' in text
        assert (SITE / name).is_file()


def test_home_loads_the_video_only_when_it_is_played() -> None:
    text = make().home()
    player = text[text.index("<video") : text.index("</video>")]
    assert 'preload="none"' in player and "controls" in player and "autoplay" not in player
    for name in VIDEO:
        assert f'"/-/site/{name}"' in player
        assert (SITE / name).is_file()
    assert (SITE / "demo.mp4").stat().st_size < 4_000_000


def test_home_has_the_tags_a_shared_link_shows() -> None:
    text = make().home()
    assert f'<meta property="og:title" content="{html.escape(pages.HOME_TITLE)}">' in text
    assert '<meta property="og:url" content="https://maps.example/">' in text
    assert "/-/site/preview.png" in text


def test_home_quotes_what_the_check_really_says() -> None:
    said = re.search(r'<pre id="check-output">(.*?)</pre>', make().home(), re.S)
    assert said
    quoted = html.unescape(re.sub(r"</?b>", "", said[1])).splitlines()
    shop = Path(__file__).parents[2] / "examples" / "shop"
    ran = subprocess.run(["archkeep", "check", str(shop)], capture_output=True, text=True)
    real = [line.strip() for line in ran.stdout.splitlines()]
    assert len(quoted) == 3 and set(quoted) <= set(real)


# --- the visit counter ---


def test_only_home_and_saved_maps_carry_the_visit_counter() -> None:
    counted = Pages(ADDRESS, (), analytics='a"b')
    for text in (counted.home(), counted.viewer(saved())):
        found = re.search(r'<script type="module" src="([^"]+)" data-cf-beacon="([^"]+)">', text)
        assert found and found[1] == pages.BEACON
        assert json.loads(html.unescape(found[2])) == {"token": 'a"b', "spa": False}
        parse(text)
    for text in (
        counted.home(filled="someone/"),
        counted.home(message="That is not a GitHub repo."),
        counted.waiting(Ask(REPO, None)),
        counted.no_map_page(REPO, NoMap("blocked")),
    ):
        assert "cf-beacon" not in text


def test_home_says_what_is_counted_only_when_it_is() -> None:
    assert 'id="privacy"' in Pages(ADDRESS, (), analytics="abc").home()
    assert 'id="privacy"' not in make().home()
    assert "cf-beacon" not in make().home() + make().viewer(saved())


# --- the waiting page ---


def test_waiting_names_the_repo_and_works_without_scripts() -> None:
    text = make().waiting(Ask(REPO, "uvicorn"))
    assert "Reading the imports of encode/uvicorn" in text
    assert "archkeep reads the code. It never runs it." in text
    for step in ("Found the repo", "Downloaded", "Drawing"):
        assert step in text
    assert "<noscript>" in text
    assert "/-/site/waiting.js" in text
    parse(text)


def test_the_message_of_the_waiting_page_is_not_styled_as_an_error() -> None:
    text = make().waiting(Ask(REPO, None))
    assert '<div id="waiting-message" role="status"></div>' in text


def test_waiting_escapes_the_package() -> None:
    text = make().waiting(Ask(Repo("a", "b"), '"><b>x</b>'))
    assert "<b>x</b>" not in text


def test_waiting_without_a_package() -> None:
    assert "Reading the imports of a/b" in make().waiting(Ask(Repo("a", "b"), None))


# --- the viewer page ---


def test_viewer_title_and_sharing_tags() -> None:
    text = make().viewer(saved())
    assert "<title>fastapi/fastapi: 27 parts, 69 dependencies</title>" in text
    assert meta(text, "description") == (
        "Architecture map of fastapi/fastapi, drawn from its imports by archkeep."
    )
    assert meta(text, "og:title") == "fastapi/fastapi: 27 parts, 69 dependencies"
    assert meta(text, "og:url") == f"{ADDRESS}/fastapi/fastapi"
    assert meta(text, "og:image") == f"{ADDRESS}/-/site/preview.png"
    assert meta(text, "twitter:card") == "summary_large_image"
    parse(text)


def test_viewer_points_at_the_map_and_loads_the_site_script() -> None:
    text = make().viewer(saved(package="libs/core"))
    assert meta(text, "archkeep-snapshot") == "/-/map/fastapi/fastapi?package=libs/core"
    assert 'src="/-/site/site.js"' in text and 'type="module"' in text
    assert "/-/site/site.css" in hrefs(text)
    assert '"/-/ui/' in text


def test_viewer_carries_the_facts_for_site_js() -> None:
    value = meta(make().viewer(saved()), "archkeep-hosted")
    assert value is not None
    assert json.loads(value) == {
        "repo": "fastapi/fastapi",
        "package": "fastapi",
        "commit": "3f2c1ab" + "0" * 33,
        "made": 1000.0,
        "checked": 2000.0,
        "packages": ["fastapi", "docs/x"],
    }


def test_viewer_counts_one_part_and_one_dependency() -> None:
    text = make().viewer(saved(boxes=1, dependencies=1))
    assert "fastapi/fastapi: 1 part, 1 dependency" in text


def test_viewer_escapes_everything_from_outside() -> None:
    bad = '"><b>x</b>'
    text = make().viewer(saved(package=bad, packages=(bad,)))
    assert "<b>x</b>" not in text
    assert "&lt;b&gt;x" in text or "%3Cb%3E" in text


# --- no map ---

SENTENCES = [
    (NoMap("not_found"), "GitHub has no public repo called encode/uvicorn.", "uvx archkeep ."),
    (
        NoMap("typescript"),
        "TypeScript works in archkeep today, but not here yet.",
        "uvx archkeep .",
    ),
    (
        NoMap("no_package"),
        "No Python package in this repo.",
        f"{ISSUES}?template=idea.yml",
    ),
    (
        NoMap("failed", commit="abc123"),
        "archkeep could not read this repo.",
        f"{ISSUES}?template=bug.yml",
    ),
    (
        NoMap("busy"),
        "Many repos are being read right now. Try again in a minute.",
        '<button type="button" class="retry">Retry</button>',
    ),
    (
        NoMap("hourly", minutes=24),
        "Your network has reached the hourly limit for new maps. Try again in 24 minutes.",
        '<button type="button" class="retry">Retry</button>',
    ),
    (
        NoMap("hourly", minutes=1),
        "Your network has reached the hourly limit for new maps. Try again in 1 minute.",
        '<button type="button" class="retry">Retry</button>',
    ),
    (
        NoMap("github"),
        "GitHub is not answering right now.",
        '<button type="button" class="retry">Retry</button>',
    ),
    (NoMap("blocked"), "This repo&#x27;s owner asked for it not to be shown.", None),
    (
        NoMap("single_file", packages=("other",)),
        "This package is a single file, so there is no map to draw.",
        "/encode/uvicorn?package=other",
    ),
]


@pytest.mark.parametrize(("problem", "sentence", "step"), SENTENCES)
def test_no_map_says_its_sentence_and_its_next_step(
    problem: NoMap, sentence: str, step: str | None
) -> None:
    text = make().no_map(REPO, problem)
    assert sentence in text
    if step:
        assert html.unescape(step) in html.unescape(text)
    assert 'action="/-/go"' in text
    parse(text)


def test_blocked_has_no_next_step() -> None:
    text = make().no_map(REPO, NoMap("blocked"))
    assert "uvx" not in text and "retry" not in text and "issues/new" not in text


def test_single_file_without_other_packages_has_no_list() -> None:
    assert "<ul" not in make().no_map(REPO, NoMap("single_file"))


def test_another_language_offers_to_ask_for_it() -> None:
    text = make().no_map(REPO, NoMap("language", language="Go"))
    assert "archkeep reads Python and TypeScript, and this repo is mostly Go." in text
    link = next(h for h in hrefs(text) if h.startswith(ISSUES))
    assert "template=idea.yml" in link
    assert "title=" in link and "problem=" in link and "Ask for Go" in text


def test_failed_issue_names_the_repo_and_commit() -> None:
    text = make().no_map(REPO, NoMap("failed", commit="abc123"))
    link = unquote(html.unescape(next(h for h in hrefs(text) if "template=bug.yml" in h)))
    assert "title=" in link and "what=" in link
    assert "encode/uvicorn" in link and "abc123" in link


def test_failed_without_a_commit_still_links_to_an_issue() -> None:
    text = make().no_map(REPO, NoMap("failed"))
    assert any("template=bug.yml" in h for h in hrefs(text))


def test_choose_lists_the_packages_in_order() -> None:
    problem = NoMap("choose", packages=("libs/core/lc_core", "libs/x"))
    found = [h for h in hrefs(make().no_map(Repo("o", "r"), problem)) if "package=" in h]
    assert found == ["/o/r?package=libs/core/lc_core", "/o/r?package=libs/x"]


def test_too_large_names_the_limit_gone_over() -> None:
    expected = {
        "files": "more than 10,000 Python files",
        "folders": "more than 10,000 folders of Python",
        "total": "more than 100 MB of Python",
        "expanded": "an archive that unpacks to more than 2 GB",
        "archive": "a download of more than 150 MB",
        "map": "a map of more than 10 MB",
    }
    for limit, words in expected.items():
        text = make().no_map(REPO, NoMap("too_large", limit=limit))  # type: ignore[arg-type]
        assert f"This repo is over the limit for the hosted viewer ({words})." in text
        assert "uvx archkeep ." in text


def test_too_large_without_a_limit_has_no_parenthesis() -> None:
    text = make().no_map(REPO, NoMap("too_large"))
    assert "This repo is over the limit for the hosted viewer." in text


def test_the_written_limits_are_the_real_ones() -> None:
    assert DEFAULT_LIMITS.files == 10_000
    assert DEFAULT_LIMITS.total == 100_000_000
    assert DEFAULT_LIMITS.expanded == 2_000_000_000
    assert MAX_ARCHIVE == 150_000_000
    assert MAX_MAP == 10_000_000
    words = " ".join(pages.LIMIT_WORDS.values())
    for number in ("10,000", "100 MB", "2 GB", "150 MB", "10 MB"):
        assert number in words


def test_outside_values_are_escaped_on_every_no_map_page() -> None:
    bad = "<b>x</b>"
    problems = [
        NoMap("language", language=bad),
        NoMap("choose", packages=('a"b', bad)),
        NoMap("failed", commit=bad),
        NoMap("single_file", packages=(bad,)),
    ]
    for problem in problems:
        text = make().no_map(Repo("o", "r"), problem)
        assert "<b>x</b>" not in text
        parse(text)


def test_a_repo_that_may_be_private_hears_that_nothing_leaves_the_machine() -> None:
    text = make().no_map(REPO, NoMap("not_found"))
    assert "Nothing leaves your machine." in text


def test_no_map_page_is_a_whole_page() -> None:
    text = make().no_map_page(REPO, NoMap("blocked"))
    assert text.startswith("<!doctype html>")
    assert "This repo&#x27;s owner asked for it not to be shown." in text
    assert "/-/site/site.css" in hrefs(text)
    parse(text)


# --- about ---


def test_about_gives_the_badge_and_a_feedback_link() -> None:
    text = make().about(REPO)
    badge = f"[![archkeep map]({ADDRESS}/-/site/badge.svg)]({ADDRESS}/encode/uvicorn)"
    assert html.escape(badge) in text
    assert any(h.startswith(ISSUES) for h in hrefs(text))
    parse(text)


# --- the files in site/ ---


def test_read_home_has_the_twelve_repos_in_order() -> None:
    home = read_home()
    assert [str(h.repo) for h in home][:3] == ["pallets/flask", "psf/requests", "encode/httpx"]
    assert len(home) == 12 and home[-1] == HomeRepo(Repo("yt-dlp", "yt-dlp"), "video downloader")
    assert all(h.caption for h in home)


def test_read_home_refuses_a_name_that_is_not_a_repo(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pages, "parse_repo", lambda owner, name: None)
    with pytest.raises(ValueError, match="not a repo"):
        read_home()


def test_the_badge_is_a_static_image() -> None:
    text = (SITE / "badge.svg").read_text()
    assert text.startswith("<svg") and "archkeep" in text and "map" in text
    assert "<script" not in text and "http" not in text.replace("http://www.w3.org/2000/svg", "")


def test_the_preview_is_the_scripts_picture() -> None:
    root = Path(__file__).parents[2]
    assert (SITE / "preview.png").read_bytes() == (root / "scripts/pages/preview.png").read_bytes()


def test_no_file_written_here_has_an_em_dash_or_names_claude() -> None:
    files = [
        Path(pages.__file__),
        Path(__file__),
        *(SITE / n for n in ("site.css", "home.json", "home.html", "badge.svg")),
    ]
    for path in files:
        text = path.read_text()
        assert "\u2014" not in text, path
        if path.name != "test_pages.py":
            assert not re.search("claude", text, re.I), path


def test_every_site_file_ships_in_the_wheel(tmp_path: Path) -> None:
    root = Path(__file__).parents[1]
    subprocess.run(["uv", "build", "--wheel", "--out-dir", str(tmp_path)], cwd=root, check=True)
    wheel = next(tmp_path.glob("*.whl"))
    names = zipfile.ZipFile(wheel).namelist()
    for name in (
        "site.css",
        "badge.svg",
        "preview.png",
        "home.json",
        "home.html",
        *PICTURES,
        *VIDEO,
    ):
        assert f"archkeep_hosted/site/{name}" in names


def _contrast(foreground: str, background: str) -> float:
    def light(colour: str) -> float:
        parts = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in parts]
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]

    high, low = sorted((light(foreground), light(background)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def test_a_button_is_readable_in_both_themes() -> None:
    css = (Path(__file__).parent.parent / "src/archkeep_hosted/site/site.css").read_text()
    light, dark = css.split("@media (prefers-color-scheme: dark)")
    for theme in (light, dark.split("}")[0]):
        accent = re.search(r"--accent: (#\w+);", theme)
        on_accent = re.search(r"--on-accent: (#\w+);", theme)
        assert accent and on_accent
        assert _contrast(on_accent.group(1), accent.group(1)) >= 4.5
    assert "color: var(--on-accent)" in css


def test_every_shell_page_gives_two_next_steps() -> None:
    pages_ = [
        make().home(),
        make().waiting(Ask(REPO, None)),
        make().no_map_page(REPO, NoMap("blocked")),
        make().no_map_page(REPO, NoMap("failed", commit="abc")),
    ]
    for text in pages_:
        footer = text[text.index('<footer class="site-footer">') : text.index("</footer>") + 9]
        assert f"<code>{pages.INSTALL}</code>" in footer
        assert "The same view for private code. Nothing leaves your machine." in footer
        feedback = [h for h in hrefs(footer) if "template=idea.yml" in h]
        assert feedback and feedback[0].startswith(ISSUES)
        assert unquote(feedback[0]).endswith("title=Feedback on archkeep")
        assert "\u2014" not in footer and "Claude" not in footer
        parse(text)
