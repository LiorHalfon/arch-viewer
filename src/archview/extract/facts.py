"""One `ast` pass per file for what grimp does not tell us (ADR 0002).

- the context of every import statement: under `if TYPE_CHECKING:` and/or inside a
  function (lazy), keyed by the statement's first line;
- whether the module defines an abstraction (`Protocol`, `ABC`, `ABCMeta`,
  `@abstractmethod`) - requirement A9;
- whether it defines any class or function at all (ADR 0032);
- dynamic imports (`importlib.import_module(...)`, `__import__(...)`) - requirement A5.

The source is parsed, never executed (N2).
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field

ABSTRACT_BASES = frozenset({"Protocol", "ABC"})
DEFINITIONS = (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
Context = frozenset[str]  # what a statement sits inside: "type_checking", "lazy"
LEAVES = (ast.Name, ast.Constant, ast.expr_context, ast.operator)  # nothing below to read


@dataclass(frozen=True, slots=True)
class DynamicImport:
    line: int
    text: str
    target: str | None


@dataclass(slots=True)
class FileFacts:
    contexts: dict[int, set[str]] = field(default_factory=dict)
    abstract: bool = False
    defines: bool = True
    dynamic: tuple[DynamicImport, ...] = ()

    def flags(self, line: int) -> set[str]:
        return set(self.contexts.get(line, ()))


def _name(node: ast.AST) -> str | None:
    """`X`, `a.X` and `X[T]` all name `X`."""
    if isinstance(node, ast.Subscript):
        node = node.value
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def _is_abstract_class(node: ast.ClassDef) -> bool:
    if any(_name(base) in ABSTRACT_BASES for base in node.bases):
        return True
    if any(k.arg == "metaclass" and _name(k.value) == "ABCMeta" for k in node.keywords):
        return True
    return any(
        isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef)
        and any(_name(d) == "abstractmethod" for d in item.decorator_list)
        for item in node.body
    )


def _dynamic_target(call: ast.Call) -> str | None:
    if call.args and isinstance(call.args[0], ast.Constant) and isinstance(call.args[0].value, str):
        return call.args[0].value
    return None


def _is_dynamic_import(call: ast.Call) -> bool:
    func = call.func
    if isinstance(func, ast.Name):
        return func.id in ("__import__", "import_module")
    return isinstance(func, ast.Attribute) and func.attr == "import_module"


def _guarded(node: ast.If) -> bool:
    return _name(node.test) == "TYPE_CHECKING"


def scan(source: str) -> FileFacts:
    """The facts of one file. A loop rather than an `ast.NodeVisitor`: a generated
    `a + b + c ...` nests as deep as it is long, past Python's recursion limit."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return FileFacts()
    facts = FileFacts(defines=False)
    dynamic: list[tuple[int, int, ast.Call]] = []
    todo: list[tuple[ast.AST, Context]] = [(tree, frozenset())]
    while todo:
        node, inside = todo.pop()
        if isinstance(node, ast.Import | ast.ImportFrom):
            facts.contexts.setdefault(node.lineno, set()).update(inside)
            continue
        if isinstance(node, DEFINITIONS):
            facts.defines = True
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda):
            inside = inside | {"lazy"}
        elif isinstance(node, ast.ClassDef) and _is_abstract_class(node):
            facts.abstract = True
        elif isinstance(node, ast.Call) and _is_dynamic_import(node):
            dynamic.append((node.lineno, node.col_offset, node))
        elif isinstance(node, ast.If) and _guarded(node):
            todo += [(child, inside | {"type_checking"}) for child in node.body]
            todo += [(child, inside) for child in node.orelse]
            continue
        for name in node._fields:
            value = getattr(node, name, None)
            if isinstance(value, list):
                todo += [(child, inside) for child in value if isinstance(child, ast.AST)]
            elif isinstance(value, ast.AST) and not isinstance(value, LEAVES):
                todo.append((value, inside))
    facts.dynamic = tuple(
        DynamicImport(line, ast.get_source_segment(source, call) or "", _dynamic_target(call))
        for line, _, call in sorted(dynamic, key=lambda found: found[:2])
    )
    return facts
