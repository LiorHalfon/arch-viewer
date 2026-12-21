"""The viewer as a static site (V21, ADR 0022): every answer the UI can ask one project for."""

import json
import re
import shutil
import struct
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from archview.server.app import create_app
from archview.server.snapshot import answers, key, page, write_site
from archview.server.state import ViewerState

REPO = Path(__file__).parent.parent
SHOP = REPO / "examples" / "shop"
ROOTS = [
    "shop",
    "shop.analytics",
    "shop.api",
    "shop.api.routers",
    "shop.db",
    "shop.orders",
    "shop.orders.checkout",
    "shop.payments",
    "shop.reports",
]
SETTINGS = [
    {},
    {"externals": "true"},
    {"hide_tests": "true"},
    {"externals": "true", "hide_tests": "true"},
]


@pytest.fixture(scope="module")
def state():
    return ViewerState(SHOP)


@pytest.fixture(scope="module")
def baked(state):
    return answers(state)


def test_a_key_is_the_endpoint_and_its_parameters_sorted_and_unencoded():
    view = key("view", {"root": "shop", "hide_tests": "true"})
    assert view == "view?hide_tests=true&root=shop"
    assert key("source", {"module": "src/a/b.ts"}) == "source?module=src/a/b.ts"
    assert key("project", {}) == "project"


def test_bakes_every_view_and_both_exports_for_every_setting(baked):
    for root in ROOTS:
        for setting in SETTINGS:
            q = {"root": root, **setting}
            assert baked[key("view", q)]["root"] == root
            assert baked[key("export", {**q, "format": "dot"})].startswith("digraph")
            assert "flowchart" in baked[key("export", {**q, "format": "mermaid"})]


def test_bakes_a_tree_per_root_with_and_without_tests(baked):
    for root in ROOTS:
        assert baked[key("tree", {"root": root})]["id"] == root
        assert baked[key("tree", {"root": root, "hide_tests": "true"})]["id"] == root


def test_bakes_the_source_of_every_file_package_inits_included(state, baked):
    files = [n.id for n in state.project.model.nodes if n.file]
    assert len(files) == 36 and "shop.orders" in files
    for module in files:
        assert baked[key("source", {"module": module})]["module"] == module


def test_bakes_the_summary_and_the_check_and_nothing_else(baked):
    assert baked["project"]["project"] == "shop"
    assert baked["project"]["watching"] is False
    assert baked["check"]["ok"] is False
    assert len(baked) == 9 * 4 * 3 + 9 * 2 + 36 + 2  # 164
    assert list(baked) == sorted(baked)


def test_an_answer_is_what_the_server_sends(state, baked):
    client = TestClient(create_app(state))
    checkout = client.get("/api/view?root=shop.orders.checkout&hide_tests=true")
    assert baked["view?hide_tests=true&root=shop.orders.checkout"] == checkout.json()
    mermaid = client.get("/api/export?format=mermaid&root=shop")
    assert baked["export?format=mermaid&root=shop"] == mermaid.text
    dot = client.get("/api/export?format=dot&root=shop.orders.checkout")
    assert baked["export?format=dot&root=shop.orders.checkout"] == dot.text
    assert 'class="violation' in dot.text and 'label="1"' in dot.text


def test_leaves_out_what_the_server_refuses(tmp_path):
    """A package that holds only tests has no tree once tests are hidden: the server
    answers 404 there, and the bake leaves that one answer out instead of failing."""
    shutil.copytree(REPO / "tests" / "fixtures" / "sample", tmp_path / "sample")
    tests = tmp_path / "sample" / "tests"
    tests.mkdir()
    (tests / "__init__.py").write_text("")
    (tests / "test_pricing.py").write_text("from sample.services import pricing\n")

    baked = answers(ViewerState(tmp_path))

    assert key("tree", {"root": "sample.tests"}) in baked
    assert key("tree", {"root": "sample.tests", "hide_tests": "true"}) not in baked
    assert key("view", {"root": "sample.tests", "hide_tests": "true"}) in baked


@pytest.mark.parametrize("name", ["statistics", "html", "encodings"])
def test_bakes_a_package_named_like_a_standard_module(tmp_path, name):
    (tmp_path / name).mkdir()
    for file, text in {"__init__": "", "a": f"from {name} import b\n", "b": "import os\n"}.items():
        (tmp_path / name / f"{file}.py").write_text(text)

    baked = answers(ViewerState(tmp_path, package=name, language="python"))
    view = baked[key("view", {"root": name})]

    assert [n["id"] for n in view["nodes"]] == [f"{name}.a", f"{name}.b"]
    assert [(e["source"], e["target"]) for e in view["edges"]] == [(f"{name}.a", f"{name}.b")]


def test_a_workspace_is_not_baked():
    with pytest.raises(ValueError, match="workspace"):
        answers(ViewerState(REPO / "tests" / "fixtures" / "workspace"))


def test_writes_the_page_the_ui_and_the_snapshot(state, tmp_path):
    out = tmp_path / "site"
    write_site(state, out, about="<p>hello</p>")

    page = (out / "index.html").read_text()
    assert '<meta name="archview-snapshot" content="snapshot.json">' in page
    assert '"/ui/' not in page and "'/ui/" not in page
    assert (out / "ui" / "app.js").is_file()
    assert (out / "ui" / "vendor" / "viz-global.js").is_file()
    snapshot = json.loads((out / "snapshot.json").read_text())
    assert snapshot["about"] == "<p>hello</p>"
    assert snapshot["answers"]["project"]["project"] == "shop"


class Head(HTMLParser):
    """What a link preview reads from a page: every <title> and every named <meta>."""

    def __init__(self, page: str):
        super().__init__()
        self.titles: list[str] = []
        self.meta: dict[str, str] = {}
        self.in_title = False
        self.feed(page)

    def handle_starttag(self, tag, attrs):
        found = dict(attrs)
        self.in_title = tag == "title"
        if tag == "meta" and (name := found.get("property") or found.get("name")):
            self.meta[name] = found["content"]

    def handle_data(self, data):
        if self.in_title:
            self.titles.append(data)

    def handle_endtag(self, tag):
        self.in_title = False


def test_the_head_given_replaces_the_viewers_title(state, tmp_path):
    head = '<title>Their repo</title>\n  <meta property="og:title" content="Their repo">'
    write_site(state, tmp_path / "given", head=head)
    write_site(state, tmp_path / "plain")

    given = Head((tmp_path / "given" / "index.html").read_text())
    assert given.titles == ["Their repo"]
    assert given.meta["og:title"] == "Their repo"
    assert given.meta["archview-snapshot"] == "snapshot.json"
    plain = Head((tmp_path / "plain" / "index.html").read_text())
    assert plain.titles == ["archview"]
    assert "og:title" not in plain.meta


def test_the_public_demo_has_a_link_preview_and_its_image(tmp_path):
    """Slack, X, LinkedIn, Reddit and Discord read these tags and fetch the image."""
    out = tmp_path / "site"
    script = REPO / "scripts" / "build_pages.py"
    subprocess.run([sys.executable, str(script), str(out)], check=True, capture_output=True)

    head = Head((out / "index.html").read_text())
    meta = head.meta
    assert head.titles == [meta["og:title"]] != ["archview"]
    assert meta["description"] == meta["og:description"] != ""
    assert meta["og:type"] == "website"
    assert meta["og:url"] == "https://liorhalfon.github.io/arch-viewer/"
    assert meta["og:image:alt"]
    assert meta["twitter:card"] == "summary_large_image"

    assert meta["og:image"].startswith(meta["og:url"])  # crawlers need an absolute URL
    image = (out / meta["og:image"].removeprefix(meta["og:url"])).read_bytes()
    assert image.startswith(b"\x89PNG")
    size = struct.unpack(">II", image[16:24])
    assert size == (int(meta["og:image:width"]), int(meta["og:image:height"])) == (1200, 630)


def test_refuses_a_folder_that_already_exists(state, tmp_path):
    with pytest.raises(FileExistsError):
        write_site(state, tmp_path)


def test_every_link_in_the_demo_note_opens_a_baked_view(baked):
    note = (REPO / "scripts" / "pages" / "about.html").read_text()
    roots = re.findall(r'href="#/([^"?]+)"', note)
    assert roots
    for root in roots:
        assert key("view", {"root": root}) in baked


def test_the_page_can_take_its_files_from_other_addresses():
    html = page(ui="/-/ui/", snapshot="/-/map/encode/uvicorn")
    assert '"ui/' not in html
    assert '<script type="module" src="/-/ui/app.js">' in html
    assert '<meta name="archview-snapshot" content="/-/map/encode/uvicorn">' in html
