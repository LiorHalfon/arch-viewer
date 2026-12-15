"""Take what the demo video shows from the real tool, so the video never drifts from it.

    npm run assets        # from video/

Analyses examples/pizzeria with archview itself, gets the three views the video walks
through, the real `archview check` output and the rules file it checks, and has
scripts/draw.mjs draw each view with the viewer's own drawing code into
src/generated/archview.ts. CI runs this and fails if the committed file is out of date.

Then it builds the pizzeria's static demo (ADR 0022) and has scripts/capture.mjs drive the
real viewer through it in a headless browser, for the scene that shows the viewer itself.
Those screenshots stay out of git; `npx playwright install chromium-headless-shell` once
gets the browser.
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from archview.server.snapshot import write_site
from archview.server.state import ViewerState

VIDEO = Path(__file__).resolve().parent.parent
DEMO = VIDEO.parent / "examples" / "pizzeria"
ROOTS = ["pizzeria", "pizzeria.kitchen", "pizzeria.kitchen.stations"]
RULES = "pizzeria/kitchen/stations/archview.toml"  # the rules file whose break the video shows
CHECK = "import sys; from archview.cli import main; sys.exit(main())"


def main() -> None:
    state = ViewerState(DEMO)
    views = {root: state.view(None if root == "pizzeria" else root) for root in ROOTS}
    check = subprocess.run(
        [sys.executable, "-c", CHECK, "check", "."], capture_output=True, text=True, cwd=DEMO
    )
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp) / "data.json"
        rules = {"path": RULES, "text": (DEMO / RULES).read_text()}
        data.write_text(json.dumps({"views": views, "check": check.stdout, "rules": rules}))
        subprocess.run(["node", "scripts/draw.mjs", str(data)], check=True, cwd=VIDEO)
        print("wrote src/generated/archview.ts")
        site = Path(tmp) / "site"
        write_site(state, site)
        subprocess.run(["node", "scripts/capture.mjs", str(site)], check=True, cwd=VIDEO)
    print("wrote public/ui/ and src/generated/ui.ts")


if __name__ == "__main__":
    main()
