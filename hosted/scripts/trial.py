"""Try the hosted viewer's parts, in the service's order, on a list of real repos.

    uv run scripts/trial.py scripts/trial-repos.txt trial/

Writes `trial/index.html`, one row per repo, `trial/results.json` with the same numbers,
and for each repo that has a map its page (`trial/maps/<owner>--<name>/`), made the way
the service will make it, so `python -m http.server` in `trial/` shows every map in the
real viewer. A repo's log is `trial/logs/<owner>--<name>.txt`. A run with a shorter list
replaces only those repos' rows. It reads no token, no environment setting and no file
but the list; it contacts the two addresses `--api` and `--archives` name, which are
GitHub's own unless a test puts a fake in their place.

Each repo runs in a process of its own, one after another, so that the peak memory is
that repo's alone and one repo cannot stop the rest. A trial tool, not part of the service.
"""

import argparse
import gzip
import html
import json
import logging
import os
import resource
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from contextlib import closing, suppress
from pathlib import Path
from typing import Any
from urllib.parse import quote

import archview_hosted.bake as bake_module
from archview.server.app import UI
from archview.server.snapshot import page
from archview_hosted.bake import bake
from archview_hosted.github import GitHub
from archview_hosted.names import Repo, parse_repo
from archview_hosted.outcomes import NoMap
from archview_hosted.packages import Found, choose, find
from archview_hosted.unpack import unpack

TIMEOUT = 600  # seconds one repo may take, all of it
LISTED = 30  # paths of packages found that results.json keeps
ALARM = 70  # seconds, a little over bake's own limit: a worker left behind ends by itself
Row = dict[str, Any]


def read_list(path: Path) -> list[tuple[Repo, str]]:
    """The repos in the list file, each with its reason. A line that is not a repo stops us."""
    repos: list[tuple[Repo, str]] = []
    for number, line in enumerate(path.read_text().splitlines(), 1):
        text, _, why = line.partition("#")
        if not text.strip():
            continue
        owner, _, name = text.strip().partition("/")
        repo = parse_repo(owner, name)
        if repo is None:
            sys.exit(f"{path}:{number}: not an owner/name: {text.strip()!r}")
        repos.append((repo, why.strip()))
    return repos


def folder(repo: Repo) -> str:
    """The name of the repo's folders and log. Case counts, as the list gives it."""
    return f"{repo.owner}--{repo.name}"


# The child: one repo, in a process of its own


def own_peak_mb() -> float | None:
    """This process's peak memory in MB. ru_maxrss is bytes on macOS and KB on Linux."""
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if not peak:
        return None
    return round(peak / (1024 * 1024 if sys.platform == "darwin" else 1024), 1)


# The worker's own memory. On Linux a child's ru_maxrss starts from its parent's size, so
# it cannot tell a small analysis from a big one. This wrapper runs the worker as it is and,
# from inside that process, reads /proc/self/status when it ends, however it ends.
# It also gives the process an alarm, so that one left behind ends by itself.
WRAPPER = """
import json, runpy, signal
signal.alarm({alarm})
try:
    runpy.run_module("archview_hosted.worker", run_name="__main__")
finally:
    try:
        kb = {{}}
        for line in open("/proc/self/status"):
            name, _, rest = line.partition(":")
            if name in ("VmHWM", "VmPeak"):
                kb[name] = int(rest.split()[0])
        open({stats!r}, "w").write(json.dumps(kb))
    except Exception:
        pass
"""


def watch_worker(stats: Path) -> None:
    """Have `bake` start the wrapper, which leaves the worker's two numbers in `stats`."""
    code = WRAPPER.format(alarm=ALARM, stats=str(stats))
    bake_module.COMMAND = (sys.executable, "-I", "-c", code)


def worker_memory(stats: Path, row: Row) -> None:
    """Memory (VmHWM, used) and Reserved (VmPeak, what RLIMIT_AS counts) in MB; blank without."""
    try:
        kb = json.loads(stats.read_text())
        row["memory_mb"] = round(kb["VmHWM"] / 1024, 1)
        row["reserved_mb"] = round(kb["VmPeak"] / 1024, 1)
    except (OSError, ValueError, KeyError):
        return


def pick(found: list[Found], repo: Repo, row: Row) -> Found:
    """The package the service would draw. Where a visitor would have to choose, the
    largest, and the row says how many there were."""
    try:
        return choose(found, repo.name, None)
    except NoMap as no:
        several = no.case == "choose" or (no.case == "single_file" and no.packages)
        if not (found and found[0].files > 1 and several):
            raise
        row["chooses"] = len(found)
        return found[0]


def counts(snapshot: bytes) -> tuple[int, int]:
    """The cycles at the top level and the warnings, as the viewer's toolbar counts them."""
    answers = json.loads(snapshot)["answers"]
    view = answers[f"view?root={answers['project']['project']}"]
    return len(view["cycles"]), len(answers["project"]["warnings"])


def make_map(repo: Repo, root: Path, out: Path, row: Row, github: GitHub) -> None:
    """The service's steps for one repo. Fills `row` as it goes, so a NoMap keeps what is known."""
    started = time.monotonic()
    facts = github.facts(repo)
    row["language"] = facts.language
    if facts.repo.key != repo.key:
        row["now_named"] = str(facts.repo)
    with closing(github.archive(facts)) as chunks:
        unpacked = unpack(chunks, root)
    row["files"] = unpacked.files
    row["download_s"] = round(time.monotonic() - started, 1)
    found = find(root, mostly_python=facts.language == "Python")
    row["package_count"] = len(found)
    row["packages"] = [package.path for package in found[:LISTED]]
    picked = pick(found, facts.repo, row)
    row["chosen"] = picked.path
    stats = root.parent / "worker-memory.txt"  # outside the folder bake deletes
    watch_worker(stats)
    started = time.monotonic()
    try:
        made = bake(root, picked.path, facts.repo, facts.commit, oversized=unpacked.oversized)
    finally:
        row["bake_s"] = round(time.monotonic() - started, 1)
        worker_memory(stats, row)
    snapshot = gzip.decompress(made.data)
    row["boxes"], row["dependencies"] = made.boxes, made.dependencies
    row["cycles"], row["warnings"] = counts(snapshot)
    row["map_bytes"] = len(made.data)
    title = f"<title>{html.escape(str(facts.repo))} - archview trial</title>"
    site = out / "maps" / folder(repo)
    site.mkdir(parents=True)
    (site / "index.html").write_text(page(head=title, ui="../../ui/"))
    (site / "snapshot.json").write_bytes(snapshot)


def child(args: argparse.Namespace) -> None:
    """Run one repo and leave its row in the work folder."""
    repo = parse_repo(*args.child.partition("/")[::2])
    assert repo is not None  # the parent checked it
    out, work = Path(args.out), Path(args.work)
    logging.basicConfig(
        filename=out / "logs" / f"{folder(repo)}.txt",
        filemode="w",
        level=logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    github = GitHub(api=args.api, archives=args.archives)
    root = work / "repo"
    root.mkdir()
    row: Row = {"status": "map"}
    try:
        make_map(repo, root, out, row, github)
    except NoMap as no:
        row.update(status="nomap", case=no.case)
        if no.language and not row.get("language"):
            row["language"] = no.language
        if no.files is not None and "files" not in row:
            row["files"] = no.files
        if no.limit is not None:
            row["limit"] = no.limit
    except Exception:
        logging.getLogger("trial").exception("the repo crashed the trial")
        row["status"] = "crash"
    row["repo_peak_mb"] = own_peak_mb()
    (work / "row.json").write_text(json.dumps(row))


# The parent: the list, the processes, the page


def run_repo(repo: Repo, out: Path, args: argparse.Namespace) -> Row:
    """One repo in a process of its own. Whatever happens, the work folder is deleted."""
    shutil.rmtree(out / "maps" / folder(repo), ignore_errors=True)
    work = Path(tempfile.mkdtemp(prefix="trial-"))
    command = [sys.executable, str(Path(__file__).resolve()), "--child", str(repo)]
    command += ["--out", str(out), "--work", str(work), "--api", args.api]
    command += ["--archives", args.archives]
    try:
        process = subprocess.Popen(
            command,
            env={**os.environ, "TMPDIR": str(work)},
            stdin=subprocess.DEVNULL,
            start_new_session=True,  # so that a timeout can end all of it
        )
        try:
            process.wait(TIMEOUT)
        except subprocess.TimeoutExpired:
            with suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
            process.wait()
            note_in_log(out, repo, f"stopped after {TIMEOUT} seconds")
            return {"status": "timeout"}
        try:
            return json.loads((work / "row.json").read_text())  # type: ignore[no-any-return]
        except (OSError, ValueError):
            note_in_log(out, repo, f"the process ended with code {process.returncode}")
            return {"status": "crash"}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def note_in_log(out: Path, repo: Repo, text: str) -> None:
    with (out / "logs" / f"{folder(repo)}.txt").open("a") as log:
        log.write(f"trial: {text}\n")


def load_rows(out: Path) -> dict[str, Row]:
    try:
        return json.loads((out / "results.json").read_text())  # type: ignore[no-any-return]
    except (OSError, ValueError):
        return {}


def save(out: Path, rows: dict[str, Row]) -> None:
    """results.json and index.html, whole and each in one step, so a stopped run leaves both."""
    for name, text in (("results.json", json.dumps(rows, indent=1)), ("index.html", table(rows))):
        (out / f"{name}.part").write_text(text)
        (out / f"{name}.part").replace(out / name)


# The page. Every value is escaped: repo names and languages come from strangers.

STYLE = (
    "body{font:14px system-ui,sans-serif;margin:1.5em}"
    "table{border-collapse:collapse}"
    "th,td{border:1px solid #ccc;padding:.3em .6em;text-align:right;vertical-align:top}"
    "th,td.l{text-align:left}"
)
COLUMNS = (
    "Repo",
    "Why it is here",
    "Result",
    "Files",
    "Packages",
    "Chosen",
    "Boxes",
    "Lines",
    "Cycles",
    "Warnings",
    "Download s",
    "Bake s",
    "Memory MB",
    "Reserved MB",
    "Map KB",
)


def cell(value: object, left: bool = False) -> str:
    text = "" if value is None else html.escape(str(value))
    return f'<td class="l">{text}</td>' if left else f"<td>{text}</td>"


def link(address: str, text: str) -> str:
    return f'<a href="{html.escape(quote(address))}">{html.escape(text)}</a>'


def result(row: Row) -> str:
    """What happened, in words: the map, or the reason there is none."""
    if row["status"] != "map" and row["status"] != "nomap":
        return {"timeout": "stopped: too slow", "crash": "crashed"}.get(row["status"], "?")
    text = "map" if row["status"] == "map" else f"no map: {row.get('case')}"
    if row.get("limit"):
        text += f" ({row['limit']})"
    if row.get("chooses"):
        text += f", visitor chooses ({row['chooses']} packages)"
    if row.get("language") and row["status"] == "nomap":
        text += f", {row['language']}"
    return text


def table_row(key: str, row: Row) -> str:
    repo = parse_repo(*key.partition("/")[::2])
    assert repo is not None
    name = folder(repo)
    shown = html.escape(key)
    if row.get("now_named"):
        shown += f" (now {html.escape(row['now_named'])})"
    if row["status"] == "map":
        where = f'<a href="{html.escape(quote(f"maps/{name}/index.html"))}">{shown}</a>'
    else:
        where = f"{shown} {link(f'logs/{name}.txt', 'log')}"
    size = row.get("map_bytes")
    cells = [
        f'<td class="l">{where}</td>',
        cell(row.get("why"), left=True),
        cell(result(row), left=True),
        cell(row.get("files")),
        cell(row.get("package_count")),
        cell(row.get("chosen"), left=True),
        cell(row.get("boxes")),
        cell(row.get("dependencies")),
        cell(row.get("cycles")),
        cell(row.get("warnings")),
        cell(row.get("download_s")),
        cell(row.get("bake_s")),
        cell(row.get("memory_mb")),
        cell(row.get("reserved_mb")),
        cell(None if size is None else round(size / 1000)),
    ]
    return f"<tr>{''.join(cells)}</tr>"


def table(rows: dict[str, Row]) -> str:
    head = "".join(f"<th>{column}</th>" for column in COLUMNS)
    body = "\n".join(table_row(key, row) for key, row in rows.items())
    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        f"<title>Hosted viewer trial</title><style>{STYLE}</style></head><body>"
        "<h1>Hosted viewer trial</h1>"
        "<p>Boxes and lines are the top view's; cycles and warnings are what the viewer shows. "
        "Memory is the analysis process's own peak; Reserved is the address space it asked for, "
        "which its limit counts. Both are blank on macOS or when it was killed.</p>"
        f"<table><tr>{head}</tr>\n{body}</table></body></html>\n"
    )


def parent(args: argparse.Namespace) -> None:
    repos = read_list(Path(args.list))
    out = Path(args.out)
    (out / "logs").mkdir(parents=True, exist_ok=True)
    shutil.copytree(UI, out / "ui", ignore=shutil.ignore_patterns("index.html"), dirs_exist_ok=True)
    rows = load_rows(out)
    for repo, why in repos:
        print(f"{repo} ...", flush=True)
        row = run_repo(repo, out, args)
        rows[str(repo)] = {**row, "why": why}
        save(out, rows)
        print(f"  {result(row)}", flush=True)
    save(out, rows)


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    cli.add_argument("list")
    cli.add_argument("out")
    cli.add_argument("--api", default="https://api.github.com", help="GitHub's API address")
    cli.add_argument("--archives", default="https://codeload.github.com", help="the archive host")
    if sys.argv[1:2] == ["--child"]:  # how the script starts itself for one repo
        hidden = argparse.ArgumentParser()
        for option in ("--child", "--out", "--work", "--api", "--archives"):
            hidden.add_argument(option, required=True)
        child(hidden.parse_args())
    else:
        parent(cli.parse_args())


if __name__ == "__main__":
    main()
