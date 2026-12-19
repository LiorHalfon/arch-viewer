"""Build the public demo: the viewer on examples/shop as a static site (ADR 0022).

    uv run scripts/build_pages.py _site

Writes the page, a copy of the UI and snapshot.json, with every answer the viewer can
ask for, into a folder that must not exist yet. What only the demo has is in
scripts/pages/: the note in about.html, and the title, tags and image a shared link
shows, in head.html and preview.png. GitHub Actions runs it on every push to main and
publishes the folder to GitHub Pages.
"""

import shutil
import sys
from pathlib import Path

from archview.server.snapshot import write_site
from archview.server.state import ViewerState

REPO = Path(__file__).resolve().parent.parent
DEMO = REPO / "examples" / "shop"
PAGES = Path(__file__).resolve().parent / "pages"


def main(out: str) -> None:
    about, head = ((PAGES / name).read_text() for name in ("about.html", "head.html"))
    write_site(ViewerState(DEMO), Path(out), about=about, head=head)
    shutil.copy(PAGES / "preview.png", out)
    print(f"wrote the shop demo to {out}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: uv run scripts/build_pages.py <out-folder>")
    main(sys.argv[1])
