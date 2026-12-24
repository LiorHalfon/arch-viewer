"""A plan: the components and imports an agent means to add, and the imports it means
to remove, before it writes the code (requirement V24, ADR 0025).

The plan is a TOML file kept outside the repo, or the same shape from the viewer's
URL. Applied to the code's model it gives the model the code will have once the plan
is built, so the views, layers, cycles and rules all run on code plus plan. Nothing
here reads the repo or writes anywhere.

    [[component]]
    id = "shop.billing"
    note = "invoices, split out of orders"

    [[import]]
    from = "shop.orders"
    to = "shop.billing"

    [[remove]]
    from = "shop.billing"
    to = "shop.web"
"""

from __future__ import annotations

import difflib
import posixpath
import re
import tomllib
from collections.abc import Iterable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from archview.model.graph import Import, Kind, Model, Node
from archview.model.index import index_of
from archview.model.language import LANGUAGES, Language
from archview.model.names import ancestors, parent, stripped_source_root, within
from archview.model.view import View, ViewEdge

KINDS = {
    "component": ("id", "note"),
    "import": ("from", "to", "note"),
    "remove": ("from", "to", "note"),
}
REQUIRED = {"component": ("id",), "import": ("from", "to"), "remove": ("from", "to")}


class PlanError(Exception):
    """The plan cannot be used as written."""


@dataclass(frozen=True, slots=True)
class PlannedComponent:
    id: str
    note: str = ""
    file: str = ""
    line: int = 0


@dataclass(frozen=True, slots=True)
class PlannedImport:
    """`source` will import `target` (a `[[import]]`), or will stop importing it (a
    `[[remove]]`). Either end may be a package, standing for everything below it."""

    source: str
    target: str
    note: str = ""
    file: str = ""
    line: int = 0


@dataclass(frozen=True, slots=True)
class Plan:
    components: tuple[PlannedComponent, ...] = ()
    imports: tuple[PlannedImport, ...] = ()
    removes: tuple[PlannedImport, ...] = ()
    source: str = ""  # where the plan came from, as errors and reports name it

    def __add__(self, other: Plan) -> Plan:
        return Plan(
            self.components + other.components,
            self.imports + other.imports,
            self.removes + other.removes,
            " + ".join(s for s in (self.source, other.source) if s),
        )


# ---------- reading ----------


def load_plan(path: Path) -> Plan:
    """The plan in the TOML file at `path`; errors name the file and the line."""
    shown = str(path)
    try:
        text = Path(path).read_text()
    except OSError as error:
        raise PlanError(f"cannot read the plan {shown}: {error.strerror or error}") from None
    return parse_plan(text, shown)


def parse_plan(text: str, shown: str) -> Plan:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise PlanError(f"plan {shown} is not valid TOML: {error}") from None
    return plan_from_data(data, shown, _header_lines(text))


def _header_lines(text: str) -> dict[str, list[int]]:
    """The line of each `[[component]]`, `[[import]]` and `[[remove]]` header, in order."""
    found: dict[str, list[int]] = {kind: [] for kind in KINDS}
    for number, line in enumerate(text.splitlines(), start=1):
        match = re.match(r"\s*\[\[\s*(\w+)\s*\]\]", line)
        if match and match.group(1) in found:
            found[match.group(1)].append(number)
    return found


def plan_from_data(data: Any, shown: str, lines: dict[str, list[int]] | None = None) -> Plan:
    """A plan from parsed TOML, or from the viewer's JSON of the same shape."""
    if not isinstance(data, dict):
        raise PlanError(f"plan {shown}: expected tables, got {type(data).__name__}")
    for key in data:
        if key not in KINDS:
            raise PlanError(f"plan {shown}: unknown table [[{key}]]{_suggest(key, KINDS)}")
    items = {kind: _entries(kind, data.get(kind, []), shown, lines) for kind in KINDS}
    return Plan(
        components=tuple(
            PlannedComponent(e["id"], e.get("note", ""), shown, n) for e, n in items["component"]
        ),
        imports=tuple(_planned_import(e, shown, n) for e, n in items["import"]),
        removes=tuple(_planned_import(e, shown, n) for e, n in items["remove"]),
        source=shown,
    )


def _entries(
    kind: str, entries: Any, shown: str, lines: dict[str, list[int]] | None
) -> list[tuple[dict[str, str], int]]:
    """The `[[kind]]` tables, each with the line it is on, or 0 when that is not known."""
    if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
        raise PlanError(f"plan {shown}: {kind} must be a list of [[{kind}]] tables")
    found = (lines or {}).get(kind, [])
    numbers = found if len(found) == len(entries) else [0] * len(entries)
    return [(_entry(kind, e, _where(shown, n)), n) for e, n in zip(entries, numbers, strict=True)]


def _planned_import(entry: dict[str, str], shown: str, line: int) -> PlannedImport:
    return PlannedImport(entry["from"], entry["to"], entry.get("note", ""), shown, line)


def _where(shown: str, line: int) -> str:
    return f"{shown}:{line}" if line else shown


def _entry(kind: str, entry: dict[str, Any], where: str) -> dict[str, str]:
    keys = KINDS[kind]
    for key in entry:
        if key not in keys:
            raise PlanError(f"plan {where}: [[{kind}]] has no key {key!r}{_suggest(key, keys)}")
    for key in REQUIRED[kind]:
        if key not in entry:
            raise PlanError(f"plan {where}: [[{kind}]] needs {key!r}")
    return {key: _text(value, kind, key, where) for key, value in entry.items()}


def _text(value: Any, kind: str, key: str, where: str) -> str:
    """The value of `key`: a note as it is, anything else a name, so not blank."""
    if key == "note" and isinstance(value, str):
        return value
    if not isinstance(value, str) or not value.strip():
        raise PlanError(f"plan {where}: [[{kind}]] {key} must be a non-empty string")
    return value.strip()


def _suggest(word: str, choices: Iterable[str]) -> str:
    close = difflib.get_close_matches(word, list(choices), n=1)
    return f"; did you mean {close[0]!r}?" if close else f"; use one of {', '.join(choices)}"


# ---------- applying ----------


@dataclass(frozen=True, slots=True)
class Applied:
    """The code's model with a plan applied.

    `model` is the code plus the plan: planned components and imports in, planned
    removals out. `added` are the planned components the code does not have yet and
    `new_imports` the planned imports it does not have yet; a planned item the code
    already has counts as built and is drawn as code. `removed` are the code's imports
    the plan takes out."""

    plan: Plan
    model: Model
    added: frozenset[str]
    new_imports: tuple[Import, ...]
    removed: tuple[Import, ...]
    notes: dict[str, str]
    planned_keys: frozenset[tuple[str, str, int, str]]

    def is_planned(self, imp: Import) -> bool:
        return _key(imp) in self.planned_keys

    def not_built(self) -> dict[str, Any]:
        """What the code does not have yet: components, imports, and removals."""
        return {
            "plan": self.plan.source,
            "components": sorted(self.added),
            "imports": [{"from": i.importer, "to": i.imported} for i in self.new_imports],
            "removes": [{"from": r.source, "to": r.target} for r in self.plan.removes],
        }


def _key(imp: Import) -> tuple[str, str, int, str]:
    return (imp.importer, imp.imported, imp.line, imp.file)


def apply_plan(model: Model, plan: Plan) -> Applied:
    """`model` with `plan` applied, after checking that every name in the plan is one
    the code or the plan has."""
    code = index_of(model).nodes
    planned = _planned_components(model, plan, code)
    seen: set[tuple[str, str]] = set()
    new_imports = _new_imports(model, plan, planned, seen)
    gone = _removed(model, plan, planned, seen)
    added = sorted(planned.keys() - code.keys())
    nodes = (*model.nodes, *(planned[k] for k in added))
    imports = (*(i for i in model.imports if i not in gone), *new_imports)
    return Applied(
        plan=plan,
        model=replace(model, nodes=nodes, imports=imports),
        added=frozenset(added),
        new_imports=new_imports,
        removed=tuple(sorted(gone, key=lambda i: (i.importer, i.imported, i.file, i.line))),
        notes={c.id: c.note for c in plan.components if c.note},
        planned_keys=frozenset(_key(i) for i in new_imports),
    )


def _new_imports(
    model: Model, plan: Plan, planned: dict[str, Node], seen: set[tuple[str, str]]
) -> tuple[Import, ...]:
    """The planned imports the code does not have yet, each one checked."""
    new = []
    for item in plan.imports:
        _check_import(model, item, planned, seen)
        if not _covered(item, model):
            new.append(_as_import(item))
    return tuple(new)


def _removed(
    model: Model, plan: Plan, planned: dict[str, Node], seen: set[tuple[str, str]]
) -> set[Import]:
    """The code's imports the plan takes out, each `[[remove]]` checked."""
    gone: set[Import] = set()
    for item in plan.removes:
        _check_remove(model, item, planned, seen)
        gone.update(_covered(item, model))
    return gone


def _planned_components(model: Model, plan: Plan, code: dict[str, Node]) -> dict[str, Node]:
    """The planned components as nodes; one with a planned component below it is a
    package, any other a module."""
    ids = {c.id for c in plan.components}
    parents = {parent(i, model.separator) for i in ids}
    nodes: dict[str, Node] = {}
    for c in plan.components:
        if c.id in nodes:
            raise PlanError(f"plan {_where(c.file, c.line)}: component {c.id} is listed twice")
        up = _place(model, c, code, ids)
        kind: Kind = "package" if c.id in parents else "module"
        nodes[c.id] = code.get(c.id) or Node(c.id, up, kind, _future_file(model, c.id, kind))
    return nodes


def _place(model: Model, c: PlannedComponent, code: dict[str, Node], planned: set[str]) -> str:
    """The package a planned component goes in: one the code has, or the plan does."""
    where = _where(c.file, c.line)
    if c.id == model.project or not within(c.id, model.project, model.separator):
        raise PlanError(
            f"plan {where}: component {c.id} is not below {model.project}; "
            f"give its full id, such as {model.project}{model.separator}{c.id}"
        )
    up = parent(c.id, model.separator)
    assert up is not None  # below the project
    if up not in code and up not in planned:
        raise PlanError(
            f"plan {where}: component {c.id} goes in {up}, which is neither in the "
            "code nor a component in the plan; plan it too"
        )
    if up in code and code[up].kind != "package":
        raise PlanError(f"plan {where}: component {c.id} goes in {up}, which is a module")
    return up


def _future_file(model: Model, node_id: str, kind: Kind) -> str | None:
    """The file a planned component will have, next to the code it goes in, so the
    rules count it as a component as they will once it is built. None when the code
    gives no place to put it."""
    language = LANGUAGES[model.language]
    if not language.module_suffix:
        return None if kind == "package" else _file_of_path_id(model, node_id)
    code = index_of(model).nodes
    # the closest package the code has: the project at least, since the plan's checks
    # put every component below it
    base = next(a for a in reversed(ancestors(node_id, model.separator)) if a in code)
    folder = _folder(model, code[base], language.package_file)
    if folder is None:
        return None
    path = posixpath.join(folder, *node_id[len(base) + 1 :].split(model.separator))
    return path + language.module_suffix if kind == "module" else _package_file(path, language)


def _package_file(folder: str, language: Language) -> str | None:
    """The file that is the package in `folder`; None where a folder has none of its own."""
    return posixpath.join(folder, language.package_file) if language.package_file else None


def _file_of_path_id(model: Model, node_id: str) -> str | None:
    """The file of an id that is a path, extension and all."""
    root = stripped_source_root(model)
    below = node_id[len(model.project) + 1 :]
    return None if root is None else posixpath.join(root, below)


def _folder(model: Model, package: Node, package_file: str | None) -> str | None:
    """The folder of a package: where its own file, if it has one, or its modules are."""
    if package.file and posixpath.basename(package.file) == package_file:
        return posixpath.dirname(package.file)
    child = next((n for n in model.nodes if n.parent == package.id and n.file), None)
    return posixpath.dirname(child.file) if child and child.file else None


def _name_error(where: str, kind: str, end: str, name: str, model: Model) -> PlanError:
    return PlanError(
        f"plan {where}: [[{kind}]] {end} = {name!r} is neither a module or package of "
        f"{model.project}, nor a third-party package it imports, nor a component in the plan"
    )


def _check_import(
    model: Model,
    item: PlannedImport,
    planned: dict[str, Node],
    seen: set[tuple[str, str]],
) -> None:
    where = _where(item.file, item.line)
    known = index_of(model).nodes.keys() | planned.keys()
    if item.source not in known or item.source in index_of(model).external:
        raise _name_error(where, "import", "from", item.source, model)
    if item.target not in known:
        raise _name_error(where, "import", "to", item.target, model)
    if item.source == item.target:
        raise PlanError(f"plan {where}: {item.source} cannot import itself")
    if (item.source, item.target) in seen:
        raise PlanError(f"plan {where}: {item.source} -> {item.target} is listed twice")
    seen.add((item.source, item.target))


def _check_remove(
    model: Model,
    item: PlannedImport,
    planned: dict[str, Node],
    seen: set[tuple[str, str]],
) -> None:
    where = _where(item.file, item.line)
    for end, name in (("from", item.source), ("to", item.target)):
        if name not in index_of(model).nodes:
            if name in planned:
                raise PlanError(f"plan {where}: [[remove]] {end} = {name!r} is only in the plan")
            raise _name_error(where, "remove", end, name, model)
    if (item.source, item.target) in seen:
        raise PlanError(
            f"plan {where}: {item.source} -> {item.target} is both added and removed, "
            "or removed twice"
        )
    seen.add((item.source, item.target))
    if not _covered(item, model):
        raise PlanError(
            f"plan {where}: the code has no import from {item.source} to {item.target} to "
            "remove; if it is gone already, delete this [[remove]]"
        )


def _covered(item: PlannedImport, model: Model) -> list[Import]:
    """The code's imports from `item.source` to `item.target`, or from and to what is
    below them."""
    sep = model.separator
    return [
        i
        for i in model.imports
        if within(i.importer, item.source, sep) and within(i.imported, item.target, sep)
    ]


def _as_import(item: PlannedImport) -> Import:
    return Import(
        importer=item.source,
        imported=item.target,
        file=item.file,
        line=item.line,
        text=f"planned: {item.source} imports {item.target}",
    )


# ---------- in a view ----------


def removed_edges(view: View, removed: Iterable[Import], sep: str) -> dict[tuple[str, str], list]:
    """The removed imports rolled up to the view's boxes, as `build_view` rolls up the
    rest: the pair of boxes each one connects, if both are in the view."""
    boxes = frozenset(n.id for n in view.nodes)
    grouped: dict[tuple[str, str], list[Import]] = {}
    for imp in removed:
        source = _owner(imp.importer, boxes, sep)
        target = _owner(imp.imported, boxes, sep)
        if source is not None and target is not None and source != target:
            grouped.setdefault((source, target), []).append(imp)
    return grouped


def _owner(name: str, boxes: frozenset[str], sep: str) -> str | None:
    return next((a for a in reversed(ancestors(name, sep)) if a in boxes), None)


def with_removals(view: View, removed: Iterable[Import], sep: str) -> View:
    """`view` plus a line for each pair of boxes the plan disconnects: the pairs whose
    every import goes. A pair that keeps some imports keeps its line as it is."""
    drawn = {(e.source, e.target) for e in view.edges}
    extra = [
        ViewEdge(
            source=s,
            target=t,
            count=len(imports),
            in_cycle=False,
            imports=tuple(imports),
            type_checking=all(i.type_checking for i in imports),
        )
        for (s, t), imports in sorted(removed_edges(view, removed, sep).items())
        if (s, t) not in drawn
    ]
    if not extra:
        return view
    edges = sorted((*view.edges, *extra), key=lambda e: (e.source, e.target))
    return replace(view, edges=tuple(edges))
