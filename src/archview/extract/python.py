"""Turn a Python code base into the model, using grimp for the import graph.

The analysed project is parsed, never imported or executed (requirement N2):
grimp locates the package on the path and reads the source, and the path entry
is removed again as soon as the graph is built. A second `ast` pass per file adds
what grimp does not report (`extract/facts.py`).
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

import grimp

from archview.extract.definitions import Counts, count
from archview.extract.discover import choose_package
from archview.extract.extractor import Extraction, Source
from archview.extract.facts import KNOWN, FileFacts, scan
from archview.extract.import_graph import import_graph
from archview.extract.readable import Unread
from archview.model.graph import UNREADABLE_FILE, ExtractionWarning, Import, Kind, Model, Node
from archview.model.language import PYTHON

NOT_READ = Counts()  # for an outside package, or a file that cannot be read


def read_python(source: Source) -> Extraction:
    """The package asked for, or the only one. Those under other `source_roots` are read
    with it (issue #10); without `source_roots` a sibling is an outside package."""
    name, packages = choose_package(source.repo, source.source_roots, source.package)
    extra = sorted((n, root) for n, root in packages.items() if n != name)
    model = build_model(
        name,
        packages[name],
        relative_to=source.repo,
        extra=tuple(extra) if source.source_roots else (),
    )
    return Extraction(
        model, source_root=packages[name], empty_roots=_empty_roots(source, packages.values())
    )


def _empty_roots(source: Source, produced: Iterable[Path]) -> tuple[str, ...]:
    """The `source_roots` with no package in them. One that holds only a package that was
    not asked for did give something: `source_roots = ["src", "plugins"]`, with `a` in one
    and `b` in the other, is not a mistake."""
    found = {root.resolve() for root in produced}
    return tuple(
        root
        for root in sorted(set(source.source_roots))
        if (source.repo / root).resolve() not in found
    )


def _source_file(module: str, source_root: Path, relative_to: Path) -> str | None:
    """`a.b.c` -> the file that defines it, relative to `relative_to`."""
    stem = source_root.joinpath(*module.split("."))
    for candidate in (stem.with_suffix(".py"), stem / "__init__.py"):
        if candidate.is_file():
            return candidate.relative_to(relative_to).as_posix()
    return None


def _is_internal(module: str, roots: frozenset[str]) -> bool:
    """True if `module`'s top-level name is the analysed package or an extra root
    (issue #10) - equivalent to `module == root or module.startswith(root + ".")`
    for whichever `root` in `roots` it belongs to, since a top-level package name
    never itself contains a dot."""
    return module.split(".")[0] in roots


def _is_stdlib(module: str, roots: frozenset[str]) -> bool:
    """True if `module` is the standard library's. The analysed code comes first: a
    project may be a package called `statistics`, and then that name is its own."""
    return module.split(".")[0] in PYTHON.stdlib and not _is_internal(module, roots)


def _kind(module: str, roots: frozenset[str], graph: grimp.ImportGraph) -> Kind:
    if not _is_internal(module, roots):
        return "external"
    return "package" if graph.find_children(module) else "module"


def _facts(
    files: dict[str, str | None], unread: tuple[Unread, ...], base: Path
) -> dict[str, FileFacts]:
    left_out = {u.module for u in unread}
    facts = {}
    for module, file in files.items():
        if file is not None and module not in left_out:
            facts[module] = scan((base / file).read_text(errors="replace"))
    return facts


def build_model(
    package: str,
    source_root: Path,
    relative_to: Path | None = None,
    extra: tuple[tuple[str, Path], ...] = (),
) -> Model:
    """Build the model for `package`, plus every other top-level package `extra`
    names (issue #10): grimp graphs them together, exactly as `extract/siblings.py`
    does for sibling packages (ADR 0013), so a module under an extra root is internal
    rather than an outside name. Each extra root is one component, named after
    itself - as the project's own root module is a component named after the
    project (ADR 0006). `Model.project` always stays `package`.
    """
    source_root = Path(source_root).resolve()
    base = Path(relative_to).resolve() if relative_to else source_root
    roots = {package: source_root} | {name: Path(root).resolve() for name, root in extra}
    names = frozenset(roots)
    graph, unread = import_graph(roots)

    internal_first = lambda m: (not _is_internal(m, names), m)  # noqa: E731
    modules = sorted((m for m in graph.modules if not _is_stdlib(m, names)), key=internal_first)
    files = {
        m: _source_file(m, roots[m.split(".")[0]], base) if _is_internal(m, names) else None
        for m in modules
    }
    facts = _facts(files, unread, base)
    imports = _imports(graph, names, files, facts)
    counts = _counts(facts, imports)

    nodes = tuple(
        _node(m, _kind(m, names, graph), files[m], counts.get(m, NOT_READ)) for m in modules
    )
    return Model(
        project=package,
        nodes=nodes,
        imports=imports,
        warnings=_warnings(names, files, facts, unread, base),
    )


def _counts(facts: dict[str, FileFacts], imports: tuple[Import, ...]) -> dict[str, Counts]:
    """How many definitions count in each module that was read."""
    return count({module: found.names for module, found in facts.items()}, imports, KNOWN)


def _node(module: str, kind: Kind, file: str | None, counts: Counts) -> Node:
    return Node(
        id=module,
        parent=None if kind == "external" else module.rpartition(".")[0] or None,
        kind=kind,
        file=file,
        definitions=counts.definitions,
        abstractions=counts.abstractions,
    )


def _imports(graph, roots: frozenset[str], files, facts) -> tuple[Import, ...]:
    found = []
    for importer in graph.modules:
        if not _is_internal(importer, roots):
            continue
        for imported in graph.find_modules_directly_imported_by(importer):
            if _is_stdlib(imported, roots):
                continue
            for detail in graph.get_import_details(importer=importer, imported=imported):
                flags = facts[importer].flags(detail["line_number"]) if importer in facts else set()
                found.append(
                    Import(
                        importer=importer,
                        imported=imported,
                        file=files.get(importer) or "",
                        line=detail["line_number"],
                        text=detail["line_contents"],
                        type_checking="type_checking" in flags,
                        lazy="lazy" in flags,
                    )
                )
    return tuple(sorted(found, key=lambda i: (i.importer, i.imported, i.line)))


def _warnings(
    roots: frozenset[str], files, facts, unread: tuple[Unread, ...], base: Path
) -> tuple[ExtractionWarning, ...]:
    """Dynamic imports whose target is not a stdlib module (A5), and the files that could
    not be read (A16), by module and line."""
    found = [
        ExtractionWarning(
            kind=UNREADABLE_FILE,
            module=u.module,
            file=u.file.relative_to(base).as_posix(),
            line=u.line,
            text=u.text,
            target=u.why,
        )
        for u in unread
    ]
    for module, file_facts in facts.items():
        for dynamic in file_facts.dynamic:
            if dynamic.target is not None and _is_stdlib(dynamic.target, roots):
                continue
            found.append(
                ExtractionWarning(
                    kind="dynamic_import",
                    module=module,
                    file=files[module] or "",
                    line=dynamic.line,
                    text=dynamic.text,
                    target=dynamic.target,
                )
            )
    return tuple(sorted(found, key=lambda w: (w.module, w.line)))
