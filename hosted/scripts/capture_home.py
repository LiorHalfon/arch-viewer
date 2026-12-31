"""Take the home page's pictures from the real viewer on examples/shop.

    cd hosted && uv run scripts/capture_home.py

Writes site/home-{map,rule,plan}-{light,dark}.png. Run it when the viewer or the shop looks
different, then look at the pictures. It needs `uv run playwright install chromium` once, or a
browser of your own in CHROMIUM."""

import os
import re
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from playwright.sync_api import FloatRect, Page, sync_playwright

REPO = Path(__file__).resolve().parents[2]
SITE = REPO / "hosted" / "src" / "archkeep_hosted" / "site"
SHOP = REPO / "examples" / "shop"
PLAN = SHOP / "plan.example.toml"
CHECKOUT = "#/shop.orders.checkout"
# The plan is one tall column, so its picture is the middle of the diagram alone.
MIDDLE: FloatRect = {"x": 200, "y": 75, "width": 560, "height": 504}


@contextmanager
def viewer(*options: str) -> Iterator[str]:
    command = ["uv", "run", "archkeep", "serve", str(SHOP), "--no-open", *options]
    with subprocess.Popen(command, cwd=REPO, stdout=subprocess.PIPE, text=True) as server:
        try:
            assert server.stdout
            found = (re.search(r"http://\S+", line) for line in server.stdout)
            yield next(match[0] for match in found if match).rstrip("/")
        finally:
            server.terminate()


def plain(page: Page, address: str) -> None:
    """The view without the file list and the legend, fitted to the window again."""
    page.goto(address)
    page.locator("#graph .node").first.wait_for()
    if page.locator("#tree").is_visible():
        page.click("#tree-toggle")
    page.click("#view-menu summary")
    page.uncheck("#opt-legend")
    page.click("#view-menu summary")


def shoot(page: Page, name: str, clip: FloatRect | None = None) -> None:
    page.click("#zoom-fit")
    page.mouse.move(2, 200)
    page.wait_for_timeout(500)
    page.screenshot(path=SITE / name, clip=clip)


def capture(page: Page, shop: str, planned: str, theme: str) -> None:
    plain(page, f"{shop}/")
    shoot(page, f"home-map-{theme}.png")
    plain(page, f"{shop}/{CHECKOUT}")
    page.locator(".edge.violation .hit").dispatch_event("click")
    shoot(page, f"home-rule-{theme}.png")
    plain(page, f"{planned}/{CHECKOUT}")
    shoot(page, f"home-plan-{theme}.png", MIDDLE)


def main() -> None:
    size = {"width": 1000, "height": 640}
    with viewer() as shop, viewer("--plan", str(PLAN)) as planned, sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.environ.get("CHROMIUM"))
        for theme in ("light", "dark"):
            page = browser.new_page(viewport=size, device_scale_factor=2, color_scheme=theme)
            capture(page, shop, planned, theme)
        browser.close()


if __name__ == "__main__":
    main()
