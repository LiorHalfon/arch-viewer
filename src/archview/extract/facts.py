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
from collections.abc import Iterator
from dataclasses import dataclass, field

ABSTRACT_BASES = frozenset({"Protocol", "ABC"})
DEFINITIONS = (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
Context = frozenset[str]  # what a statement sits inside: "type_checking", "lazy"
LAZY = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)  # what they hold runs later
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
    return any(_is_abstract_method(item) for item in node.body)


def _is_abstract_method(node: ast.stmt) -> bool:
    return isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and any(
        _name(d) == "abstractmethod" for d in node.decorator_list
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
    dynamic: list[ast.Call] = []
    todo: list[tuple[ast.AST, Context]] = [(tree, frozenset())]
    while todo:
        node, inside = todo.pop()
        if isinstance(node, ast.Import | ast.ImportFrom):
            facts.contexts.setdefault(node.lineno, set()).update(inside)
            continue
        if isinstance(node, ast.Call) and _is_dynamic_import(node):
            dynamic.append(node)
        _note_definition(node, facts)
        todo += _below(node, inside)
    facts.dynamic = tuple(
        DynamicImport(
            call.lineno, ast.get_source_segment(source, call) or "", _dynamic_target(call)
        )
        for call in sorted(dynamic, key=lambda call: (call.lineno, call.col_offset))
    )
    return facts


def _note_definition(node: ast.AST, facts: FileFacts) -> None:
    if isinstance(node, DEFINITIONS):
        facts.defines = True
    if isinstance(node, ast.ClassDef) and _is_abstract_class(node):
        facts.abstract = True


def _below(node: ast.AST, inside: Context) -> list[tuple[ast.AST, Context]]:
    """What to read next: the nodes in `node`, each with the context it sits in."""
    if isinstance(node, ast.If) and _guarded(node):
        typed = inside | {"type_checking"}
        return [*((child, typed) for child in node.body), *((e, inside) for e in node.orelse)]
    if isinstance(node, LAZY):
        inside = inside | {"lazy"}
    return [(child, inside) for child in _children(node)]


def _children(node: ast.AST) -> Iterator[ast.AST]:
    for name in node._fields:
        value = getattr(node, name, None)
        if isinstance(value, list):
            yield from (child for child in value if isinstance(child, ast.AST))
        elif isinstance(value, ast.AST) and not isinstance(value, LEAVES):
            yield value
