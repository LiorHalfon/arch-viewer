"""Runs in a process of its own: archview on one package, shaped into a saved map.

Started as `python -I -m archview_hosted.worker <work folder>`. It reads `request.json`
there, and writes `map.json.gz` and `facts.json`. It imports nothing of ours, and
archview only once its memory limit is set, so that the limit covers the analysis.
"""

import gzip
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

LARGER = "larger than 2 MB"


def _prefixed(value: Any, prefix: str) -> Any:
    """`value` with `prefix` in front of every string under a `file` key, at any depth."""
    if isinstance(value, dict):
        return {
            key: prefix + item
            if key == "file" and isinstance(item, str)
            else _prefixed(item, prefix)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_prefixed(item, prefix) for item in value]
    return value


def _unquoted(value: Any) -> Any:
    """`value` with no text of the repo's files in it: archview quotes up to 80 characters
    of a line it cannot read, and only the import lines of the other warnings may stay."""
    if isinstance(value, dict):
        blank = value.get("kind") == "unreadable_file" and "text" in value
        return {
            key: "" if blank and key == "text" else _unquoted(item) for key, item in value.items()
        }
    if isinstance(value, list):
        return [_unquoted(item) for item in value]
    return value


def _oversized_warning(module: str, file: str) -> dict[str, Any]:
    """In the shape archview gives its own unreadable files."""
    return {
        "kind": "unreadable_file",
        "module": module,
        "file": file,
        "line": 1,
        "text": "",
        "target": LARGER,
    }


def shape(
    answers: dict[str, Any], prefix: str, repo: str, oversized: Sequence[str]
) -> dict[str, Any]:
    """The answers as the saved map holds them: paths from the repo's top, no file text,
    and a warning for each file over the size limit. One outside the package is ignored."""
    shaped: dict[str, Any] = _unquoted(_prefixed(answers, prefix))
    shaped["project"]["repo"] = repo
    sources = [a for key, a in shaped.items() if key.startswith("source?")]
    modules = {a["file"]: a for a in sources if a.get("file")}
    for answer in sources:
        answer["text"] = None
    for file in sorted(set(oversized) & modules.keys()):
        warning = _oversized_warning(modules[file]["module"], file)
        shaped["project"]["warnings"].append(warning)
        modules[file]["warnings"].append(warning)
    return shaped


def run(work: Path) -> None:
    """Analyse the package in `work` and write what the request asks for."""
    from archview.server.snapshot import answers
    from archview.server.state import ViewerState

    request = json.loads((work / "request.json").read_text())
    state = ViewerState(work, package=request["package"], language="python")
    shaped = shape(answers(state), request["prefix"], request["repo"], request["oversized"])
    root = shaped.get(f"view?root={shaped['project']['project']}")
    if root is None:  # one importable module: nothing to draw, and the viewer would fail
        (work / "facts.json").write_text(json.dumps({"single_file": True}))
        return
    saved = {
        "about": request["about"],
        "about_title": request["about_title"],
        "about_open": False,
        "raw": request["raw"],
        "answers": shaped,
    }
    # mtime=0, so that the same input gives the same bytes.
    text = json.dumps(saved, separators=(",", ":")).encode()
    (work / "map.json.gz").write_bytes(gzip.compress(text, mtime=0))
    # The two numbers the viewer's header shows on opening: the root view's boxes and lines.
    facts = {
        "boxes": len(root["nodes"]),
        "dependencies": len(root["edges"]),
        "files": shaped["project"]["modules"],
    }
    (work / "facts.json").write_text(json.dumps(facts))


def _limit_memory(memory: int) -> None:
    """Cap the address space on Linux, where it is enforced; a failure stops the worker."""
    if sys.platform.startswith("linux"):
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (memory, memory))


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    _limit_memory(json.loads((folder / "request.json").read_text())["memory"])
    run(folder)
