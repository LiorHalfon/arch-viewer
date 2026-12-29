"""Turn what the TypeScript compiler reports into the model (ADR 0010).

`typescript.mjs` runs in Node with the analysed repo's own `typescript` package and
prints raw facts per file (the format is documented on `read_facts`); every decision
about ids, kinds, externals and warnings is made here. Ids are paths below the source
root, prefixed by the project and keeping the file extension, split by '/'.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from archview.extract.definitions import Counts, Definition, Known, Names, count
from archview.extract.errors import ExtractionError
from archview.extract.extractor import Extraction, Source
from archview.model.graph import ExtractionWarning, Import, Model, Node
from archview.model.language import TYPESCRIPT
from archview.model.names import ancestors, parent

SEP = "/"
CODE = re.compile(r"\.(ts|tsx|mts|cts|js|jsx|mjs|cjs)$")
DECLARATION = re.compile(r"\.d\.(ts|mts|cts)$")
NON_CODE = re.compile(
    r"\.(png|jpe?g|gif|svg|webp|avif|ico|bmp|css|scss|sass|less|json|md|mdx|html|txt"
    r"|woff2?|ttf|otf|eot|mp3|mp4|wav|webm|lottie|riv|wasm|graphql|gql|ya?ml)$",
    re.IGNORECASE,
)
ROOT_CONFIG = re.compile(r"^[^/]*\.config\.[^/]+$")  # vite.config.ts, next.config.mjs
OUTSIDE = "../"  # a `references` sibling package: an external, never a module of this repo
SCRIPT = Path(__file__).with_name("typescript.mjs")
# An interface from elsewhere may have methods, so one that extends it counts (ADR 0048).
KNOWN = Known(unknown_behaves=True)
NOT_READ = Counts()  # for a file that is imported but not listed in the tsconfig
TIMEOUT = 120  # seconds; a wedged toolchain must not hang `check` in CI or the watcher


def read_facts(repo: Path, tsconfig: Path) -> dict[str, Any]:
    """Run `typescript.mjs` on the project and return what it prints.

    `{"files": [{"file", "names": {"definitions", "imported"}, "imports": [{"specifier",
    "resolved", "line", "text", "type_only", "lazy", "dynamic", "builtin", "alias"}]}]}` -
    paths relative to `repo`; `names` has the fields of `Names` (ADR 0048);
    `specifier` is None only for a dynamic import; `alias`: an unresolved specifier that
    matches a tsconfig `paths` pattern pointing inside the repo.
    """
    node = shutil.which("node")
    if node is None:
        raise ExtractionError("node not found on PATH; archview needs Node.js to read TypeScript")
    try:
        done = subprocess.run(
            [node, str(SCRIPT), str(repo), str(tsconfig)],
            capture_output=True,
            text=True,
            check=False,
            timeout=TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        raise ExtractionError(
            f"{SCRIPT.name} did not finish within {TIMEOUT}s on {repo}; check the tsconfig"
        ) from None
    if done.returncode != 0:
        raise ExtractionError(done.stderr.strip() or f"{SCRIPT.name} exited with {done.returncode}")
    try:
        return json.loads(done.stdout)
    except ValueError as error:
        raise ExtractionError(f"{SCRIPT.name} printed no JSON: {error}") from None


# The kinds of target that become a warning instead of an import, and that warning's kind.
WARNED = {"dynamic": "dynamic_import", "unresolved": "unresolved_import"}


@dataclass(frozen=True, slots=True)
class Target:
    """Where one import goes: `internal` (a repo file), `external` (an npm package),
    `drop` (builtin, declaration, asset), `unresolved` or `dynamic` (warnings)."""

    kind: str
    name: str | None = None


def _package_name(specifier: str) -> str:
    """`react-native/Libraries/x` -> `react-native`; `@expo/vector-icons/x` -> `@expo/vector-icons`."""  # noqa: E501
    parts = specifier.split("/")
    return "/".join(parts[:2]) if specifier.startswith("@") and len(parts) > 1 else parts[0]


def _is_bare(specifier: str) -> bool:
    return not specifier.startswith((".", "/"))


def _external_name(specifier: str, resolved: str) -> str:
    """The package a bare specifier names; else the package or folder the file sits in."""
    if _is_bare(specifier) and not specifier.startswith("~"):
        return _package_name(specifier)
    parts = resolved.split("/")
    if "node_modules" in parts:
        last = max(i for i, p in enumerate(parts) if p == "node_modules")
        return _package_name("/".join(parts[last + 1 :]))
    ups = next((i for i, p in enumerate(parts) if p != ".."), len(parts) - 1)
    return SEP.join(parts[: ups + 1])


def classify(fact: dict[str, Any]) -> Target:
    specifier, resolved = fact["specifier"], fact["resolved"]
    if fact["dynamic"]:
        return Target("dynamic")
    if fact["builtin"]:
        return Target("drop")
    if resolved is not None:
        return _resolved_target(specifier, resolved)
    if NON_CODE.search(specifier.split("?")[0]):
        return Target("drop")
    if not _is_bare(specifier) or fact["alias"]:
        return Target("unresolved")
    return Target("external", _package_name(specifier))


def _resolved_target(specifier: str, resolved: str) -> Target:
    if "node_modules" in resolved.split("/") or resolved.startswith("../"):
        return Target("external", _external_name(specifier, resolved))
    if DECLARATION.search(resolved) or not CODE.search(resolved):
        return Target("drop")
    return Target("internal", resolved)


def find_source_root(files: Iterable[str]) -> str:
    """The one top-level directory every file lies under (`src`), else '' (the repo)."""
    tops = {f.split(SEP)[0] if SEP in f else "" for f in files}
    return next(iter(tops)) if len(tops) == 1 and "" not in tops else ""


def _below(file: str, root: str) -> bool:
    return not root or file.startswith(root + SEP)


def build_model(facts: dict[str, Any], project: str, source_root: str | None = None) -> Model:
    """The model of one TypeScript project; `source_root` (relative to the repo) is
    found with `find_source_root` when not given, and files outside it are left out."""
    files = {f["file"]: f for f in facts["files"] if _is_own(f["file"])}
    targets = {
        (file, index): classify(fact)
        for file, entry in files.items()
        for index, fact in enumerate(entry["imports"])
    }
    internal = set(files) | _reached_files(targets.values())
    root = find_source_root(internal) if source_root is None else source_root.strip(SEP)
    ids = _ids(internal, project, root)
    imports, warnings = _imports(files, targets, ids, project)
    externals = sorted({i.imported for i in imports} - set(ids.values()))
    return Model(
        project=project,
        nodes=(
            *_tree(project, ids, _counts(files, ids, imports)),
            *(Node(e, None, "external") for e in externals),
        ),
        imports=tuple(sorted(imports, key=lambda i: (i.importer, i.imported, i.line))),
        language=TYPESCRIPT.name,
        warnings=tuple(sorted(warnings, key=lambda w: (w.module, w.line))),
        separator=SEP,
    )


def _counts(files: dict[str, Any], ids: dict[str, str], imports: list[Import]) -> dict[str, Counts]:
    """How many definitions count in each file, by its id."""
    names = {ids[file]: _names(found["names"]) for file, found in files.items() if file in ids}
    return count(names, imports, KNOWN)


def _names(found: dict[str, Any]) -> Names:
    return Names(
        tuple(Definition(**{**d, "bases": tuple(d["bases"])}) for d in found["definitions"]),
        {here: tuple(map(tuple, there)) for here, there in found.get("imported", {}).items()},
    )


def _is_own(file: str) -> bool:
    return not ROOT_CONFIG.match(file) and not file.startswith(OUTSIDE)


def _reached_files(targets: Iterable[Target]) -> set[str]:
    """The repo's own files that an import reaches, read or not."""
    names = {t.name for t in targets if t.kind == "internal" and t.name}
    return {name for name in names if not ROOT_CONFIG.match(name)}


def _ids(files: Iterable[str], project: str, root: str) -> dict[str, str]:
    """Each file below `root` with its id: the project, then its path below `root`."""
    return {
        file: f"{project}{SEP}{file[len(root) + 1 :] if root else file}"
        for file in sorted(files)
        if _below(file, root)
    }


def _tree(project: str, ids: dict[str, str], counts: dict[str, Counts]) -> list[Node]:
    """The project, every directory on the way to a file, and the files."""
    nodes = {project: Node(project, None, "package")}
    for file, node_id in ids.items():
        for directory in ancestors(node_id, SEP)[1:-1]:
            nodes.setdefault(directory, Node(directory, parent(directory, SEP), "package"))
        found = counts.get(node_id, NOT_READ)
        nodes[node_id] = Node(
            id=node_id,
            parent=parent(node_id, SEP),
            kind="module",
            file=file,
            definitions=found.definitions,
            abstractions=found.abstractions,
        )
    return sorted(nodes.values(), key=lambda n: n.id)


def _imports(files, targets, ids, project) -> tuple[list[Import], list[ExtractionWarning]]:
    imports: list[Import] = []
    warnings: list[ExtractionWarning] = []
    for file in sorted(f for f in files if f in ids):
        importer = ids[file]
        for index, fact in enumerate(files[file]["imports"]):
            target = targets[(file, index)]
            if target.kind in WARNED:
                warnings.append(
                    ExtractionWarning(
                        WARNED[target.kind],
                        importer,
                        file,
                        fact["line"],
                        fact["text"],
                        fact["specifier"],
                    )
                )
                continue
            imported = _imported(target, ids, project)
            if imported is None or imported == importer:
                continue
            imports.append(
                Import(
                    importer,
                    imported,
                    file,
                    fact["line"],
                    fact["text"],
                    fact["type_only"],
                    fact["lazy"],
                    # tsc already resolved this; `imported` may squash it to a package
                    # name, so keep what it actually reached (issue #4).
                    resolved=fact["resolved"],
                )
            )
    return imports, warnings


def _imported(target: Target, ids: dict[str, str], project: str) -> str | None:
    if target.kind == "internal":
        return ids.get(target.name or "")
    if target.kind == "external" and target.name and target.name != project:
        return target.name  # a package importing itself by name would clash with the root
    return None


def npm_name(repo: Path) -> str | None:
    """The `name` in `package.json`, `@scope/` and all; None when there is no usable one."""
    try:
        data = json.loads((repo / "package.json").read_text())
    except (OSError, ValueError):
        return None
    name = data.get("name") if isinstance(data, dict) else None
    return name if isinstance(name, str) and name else None


def unscoped(name: str) -> str:
    return name.rpartition("/")[2]


def find_tsconfigs(repo: Path, limit: int = 5) -> list[str]:
    """`tsconfig.json` files below `repo`, outside node_modules and hidden directories."""
    found = []
    for directory, subdirs, files in os.walk(repo):
        subdirs[:] = sorted(d for d in subdirs if d != "node_modules" and not d.startswith("."))
        if "tsconfig.json" in files:
            found.append((Path(directory) / "tsconfig.json").relative_to(repo).as_posix())
    return sorted(found)[:limit]


def read_typescript(source: Source) -> Extraction:
    """The TypeScript project at the repo, named after its npm package or its folder. A
    workspace's packages import each other by the npm name, with or without the scope."""
    if len(source.source_roots) > 1:
        raise ExtractionError(
            "a TypeScript project has one source root; "
            f"source_roots lists {len(source.source_roots)}"
        )
    repo = source.repo.resolve()
    facts = read_facts(repo, _tsconfig(repo, source.tsconfig or "tsconfig.json"))
    npm = npm_name(repo)
    project = source.package or (unscoped(npm) if npm else repo.name)
    root = source.source_roots[0] if source.source_roots else None
    return Extraction(
        build_model(facts, project, root),
        known_as=frozenset({npm, unscoped(npm)}) if npm else frozenset(),
    )


def _tsconfig(repo: Path, wanted: str) -> Path:
    if not (repo / wanted).is_file():
        found = find_tsconfigs(repo)
        hint = f"; found {', '.join(found)} - pick one with --tsconfig" if found else ""
        raise ExtractionError(f"no {wanted} in {repo}{hint}")
    return repo / wanted
