"""The viewer without a server (V21, ADR 0022).

Every answer the UI can ask one project for, baked in advance, so the viewer runs as a
static site: the public demo on GitHub Pages is the shop built this way.
"""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable, Iterator
from contextlib import suppress
from functools import partial
from pathlib import Path
from typing import Any

from archview.model.graph import Node
from archview.server.app import UI
from archview.server.state import NotFound, ViewerState

TITLE = "<title>archview</title>"
SETTINGS = [(False, False), (True, False), (False, True), (True, True)]  # externals, hide_tests


def key(endpoint: str, params: dict[str, str]) -> str:
    """`view?hide_tests=true&root=x`: the endpoint and its parameters sorted by name,
    unencoded, so Python and the browser agree however each percent-encodes.
    snapshot.js builds the same key from a request path."""
    query = "&".join(f"{name}={value}" for name, value in sorted(params.items()))
    return f"{endpoint}?{query}" if query else endpoint


def _flags(externals: bool, hide_tests: bool) -> dict[str, str]:
    """The options as the UI sends them: present, as "true", only when on."""
    flags = {"externals": externals, "hide_tests": hide_tests}
    return {name: "true" for name, on in flags.items() if on}


def answers(state: ViewerState) -> dict[str, Any]:
    """The summary, the check, and for every package a view and both exports under
    each Hide tests and third-party setting, its tree with and without tests, and the
    source of every file. What the server would refuse with a 404 is left out: the
    check without a usable rules file, the tree of a package that holds only tests
    once tests are hidden."""
    project = state.project
    if state.workspace is not None or project is None:
        raise ValueError("a workspace snapshot is not supported")
    baked: dict[str, Any] = {"project": state.summary()}
    for asked, answer in _questions(state, project.model.nodes):
        with suppress(NotFound):
            baked[asked] = answer()
    return dict(sorted(baked.items()))


Question = tuple[str, Callable[[], Any]]


def _questions(state: ViewerState, nodes: tuple[Node, ...]) -> Iterator[Question]:
    """Every request the UI can make, as its key and what answers it."""
    yield "check", state.check
    for root in sorted({n.parent for n in nodes if n.parent}):
        yield from _about_package(state, root)
    for node in nodes:
        if node.file:
            yield key("source", {"module": node.id}), partial(state.source, node.id)


def _about_package(state: ViewerState, root: str) -> Iterator[Question]:
    for externals, hide_tests in SETTINGS:
        q = {"root": root, **_flags(externals, hide_tests)}
        yield key("view", q), partial(state.view, root, externals, hide_tests)
        for fmt in ("dot", "mermaid"):
            export = partial(state.export, root, fmt, externals, hide_tests)
            yield key("export", {**q, "format": fmt}), export
    for hide_tests in (False, True):
        q = {"root": root, **_flags(False, hide_tests)}
        yield key("tree", q), partial(state.tree, root, hide_tests)


def page(head: str = TITLE, ui: str = "ui/", snapshot: str = "snapshot.json") -> str:
    """The viewer's HTML: `head` in place of its `<title>` (HTML, so escaping what it
    holds is the caller's), every address into the UI starting with `ui` instead of
    `ui/`, and the meta tag that puts app.js in snapshot mode, naming `snapshot`."""
    html = (UI / "index.html").read_text()
    meta = f'<meta name="archview-snapshot" content="{snapshot}">'
    for old, new in ((TITLE, head.strip()), ("</head>", f"  {meta}\n</head>")):
        if old not in html:
            raise ValueError(f"the viewer's index.html has no {old}")
        html = html.replace(old, new, 1)
    return html.replace('"ui/', f'"{ui}')


def write_site(state: ViewerState, out: Path, about: str | None = None, head: str = TITLE) -> None:
    """The viewer as a static site in `out`, which must not exist yet: the page, with
    the tag that puts app.js in snapshot mode, the UI beside it, and `snapshot.json`
    holding the answers and `about`, the note the viewer opens in its side panel. `head`
    is HTML that replaces the page's `<title>`: a title of the site's own and whatever
    tags go with it, such as a link preview's. Escaping what it holds is the caller's."""
    out.mkdir(parents=True)
    shutil.copytree(UI, out / "ui", ignore=shutil.ignore_patterns("index.html"))
    (out / "index.html").write_text(page(head))
    snapshot = {"about": about, "answers": answers(state)}
    (out / "snapshot.json").write_text(json.dumps(snapshot, separators=(",", ":")))
