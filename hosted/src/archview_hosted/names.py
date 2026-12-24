"""What a repo, a package path and an ask are, by GitHub's naming rules."""

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

_OWNER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,38}")
_NAME = re.compile(r"[A-Za-z0-9._-]{1,100}")
_GITHUB_HOSTS = ("github.com", "www.github.com")
_MAX_PATH = 300


@dataclass(frozen=True, slots=True)
class Repo:
    owner: str
    name: str

    def __str__(self) -> str:
        return f"{self.owner}/{self.name}"

    @property
    def key(self) -> str:
        """The repo as GitHub compares it: case does not matter."""
        return str(self).lower()


@dataclass(frozen=True, slots=True)
class Ask:
    repo: Repo
    package: str | None  # "libs/core/langchain_core", or None for the one we choose


def parse_repo(owner: str, name: str) -> Repo | None:
    """The repo GitHub could have, or None. A trailing ".git" is not part of the name."""
    name = name.removesuffix(".git")
    if not _OWNER.fullmatch(owner) or not _NAME.fullmatch(name) or name in (".", ".."):
        return None
    return Repo(owner, name)


def repo_from_text(text: str, own_host: str) -> Repo | None:
    """The repo in what people paste into the home page, or None."""
    try:
        host, path = _split(text.strip())
    except ValueError:  # urlsplit refuses some addresses, such as an unclosed "["
        return None
    if host is not None and host not in (*_GITHUB_HOSTS, own_host.lower()):
        return None
    parts = [part for part in path.split("/") if part]
    return parse_repo(parts[0], parts[1]) if len(parts) >= 2 else None


def is_package_path(text: str) -> bool:
    """A folder inside a repo: `/`-separated, no empty part, no part that starts with a dot."""
    if not text or len(text) > _MAX_PATH or "\\" in text:
        return False
    parts = text.split("/")
    return all(part and not part.startswith(".") and part.isprintable() for part in parts)


def _split(text: str) -> tuple[str | None, str]:
    """The host, when the text names one, and the path after it."""
    text = re.split(r"[?#]", text, maxsplit=1)[0]
    if text.startswith("git@"):  # git@github.com:owner/name.git
        host, _, path = text.removeprefix("git@").partition(":")
        return host.lower(), path
    if "://" in text:
        parsed = urlsplit(text)
        return (parsed.hostname or "").lower(), parsed.path
    first, _, rest = text.partition("/")
    if "." in first:  # an owner has no dot, so this is a host without its scheme
        return first.lower(), rest
    return None, text
