"""Settings and wiring: reads the environment, builds the parts and runs the service."""

import json
import logging
import os
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
from urllib.parse import urlsplit

import uvicorn
from fastapi import FastAPI

from archkeep_hosted.draw import Drawer
from archkeep_hosted.github import GitHub
from archkeep_hosted.jobs import Jobs
from archkeep_hosted.names import Ask
from archkeep_hosted.pages import HomeRepo, Pages, read_home
from archkeep_hosted.store import Store
from archkeep_hosted.web import create_app

START = "start"  # the label the home repos are queued under, so no visitor's limit is used


@dataclass(frozen=True, slots=True)
class Settings:
    address: str
    data: Path
    token: str | None = field(repr=False)
    port: int
    host: str
    visitor_header: str | None
    maps_gb: float = 4.0  # the store's limit for saved maps, in GB of .json.gz
    analytics: str | None = None  # the site's Cloudflare Web Analytics token; it is public


def read_settings(env: Mapping[str, str]) -> Settings:
    port = int(env.get("PORT", "8000"))
    address = env.get("HOSTED_ADDRESS") or f"http://localhost:{port}"
    return Settings(
        address.rstrip("/"),
        Path(env.get("HOSTED_DATA", "./data")),
        env.get("GITHUB_TOKEN") or None,
        port,
        env.get("HOSTED_HOST", "127.0.0.1"),
        env.get("HOSTED_VISITOR_HEADER") or None,
        float(env.get("HOSTED_MAPS_GB", "4")),
        env.get("HOSTED_ANALYTICS_TOKEN") or None,
    )


def parse_blocked(text: str) -> frozenset[str]:
    lines = (line.strip().lower() for line in text.splitlines())
    return frozenset(line for line in lines if line and not line.startswith("#"))


def read_blocked() -> frozenset[str]:
    return parse_blocked((resources.files("archkeep_hosted") / "blocked.txt").read_text("utf-8"))


def configure_logging() -> None:
    """The HTTP client's request lines hold repo names, so only its warnings are kept."""
    logging.basicConfig(level=logging.INFO)
    for name in ("httpx2", "httpx"):
        logging.getLogger(name).setLevel(logging.WARNING)


def build(settings: Settings, github: GitHub) -> FastAPI:
    """The app and its parts. GitHub's addresses belong to `github`, never to a setting."""
    store = Store(settings.data, limit=int(settings.maps_gb * 1_000_000_000))
    blocked = read_blocked()
    pages = Pages(settings.address, read_home(), settings.analytics)
    drawer = Drawer(github, store, blocked=blocked, about=pages.about)
    # `path` takes no store lock: `jobs.ask` holds its own lock while it asks.
    jobs = Jobs(drawer, present=lambda saved: store.path(saved).is_file())
    app = create_app(
        store,
        jobs,
        pages,
        blocked=blocked,
        own_host=urlsplit(settings.address).hostname or "",
        visitor_header=settings.visitor_header,
    )
    app.state.store = store
    app.state.jobs = jobs
    return app


def queue_home(store: Store, jobs: Jobs, home: Sequence[HomeRepo]) -> None:
    """Asks for the map of each home repo that has none, outside any visitor's limit."""
    for item in home:
        ask = Ask(item.repo, None)
        if store.find(ask) is None:
            jobs.ask(ask, START, check=True)


def server_config(app: FastAPI, settings: Settings) -> uvicorn.Config:
    # No access log: it would write visitors' addresses and every name they type.
    return uvicorn.Config(app, host=settings.host, port=settings.port, access_log=False)


def serve(settings: Settings) -> None:
    configure_logging()
    app = build(settings, GitHub(settings.token))
    queue_home(app.state.store, app.state.jobs, read_home())
    uvicorn.Server(server_config(app, settings)).run()


def stats(settings: Settings) -> None:
    print(json.dumps(Store(settings.data).summary(), indent=2, sort_keys=True))


def main(argv: Sequence[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    settings = read_settings(os.environ)
    command = args[0] if args else "serve"
    if command not in ("serve", "stats"):
        sys.exit("usage: archkeep-hosted [serve|stats]")
    (serve if command == "serve" else stats)(settings)
