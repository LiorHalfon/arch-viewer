"""One `ast` pass per file for what grimp does not tell us (ADR 0002).

- the context of every import statement: under `if TYPE_CHECKING:` and/or inside a
  function (lazy), keyed by the statement's first line;
- the classes and functions the module defines, which of them are abstractions (`Protocol`,
  `ABC`, `ABCMeta`, `@abstractmethod`) or data, and where the names it imports come from:
  what `definitions.py` needs to say which of them count - requirement A9, ADR 0048;
- dynamic imports (`importlib.import_module(...)`, `__import__(...)`) - requirement A5.

The source is parsed, never executed (N2).
"""

from __future__ import annotations

import ast
import builtins
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field

from archview.extract.definitions import Definition, Known, Names

ABSTRACT_BASES = frozenset({"Protocol", "ABC"})
DATA_DECORATORS = frozenset({"dataclass", "define", "frozen"})  # the last two are attrs'
# Methods that check or convert a Pydantic model's values, which no other code calls.
HOOKS = frozenset(
    {
        "field_validator",
        "model_validator",
        "validator",
        "root_validator",
        "field_serializer",
        "model_serializer",
    }
)
KNOWN = Known(
    errors=frozenset(
        name
        for name, value in vars(builtins).items()
        if isinstance(value, type) and issubclass(value, BaseException)
    ),
    data=frozenset(
        {"BaseModel", "BaseSettings", "RootModel", "SQLModel", "NamedTuple", "TypedDict"}
        | {"Enum", "StrEnum", "IntEnum", "Flag", "IntFlag"}
    ),
)
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
DEFINITIONS = (ast.ClassDef, *FUNCTIONS)
BLOCKS = (ast.stmt, ast.excepthandler, ast.match_case)  # what can hold a definition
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
    names: Names = field(default_factory=Names)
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


def _dotted(node: ast.expr) -> str:
    """A base class as it is written: `X`, or `a.b.X`, without the `[T]`. Empty for a call."""
    if isinstance(node, ast.Subscript):
        node = node.value
    if isinstance(node, ast.Attribute):
        return f"{_dotted(node.value)}.{node.attr}"
    return _name(node) or ""


def _decorators(node: ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef) -> set[str | None]:
    """What a definition is decorated with: `@x`, `@a.x` and `@x(...)` are all `x`."""
    return {_name(d.func if isinstance(d, ast.Call) else d) for d in node.decorator_list}


def _is_abstract_class(node: ast.ClassDef) -> bool:
    if any(_name(base) in ABSTRACT_BASES for base in node.bases):
        return True
    if any(k.arg == "metaclass" and _name(k.value) == "ABCMeta" for k in node.keywords):
        return True
    return any(_is_abstract_method(item) for item in node.body)


def _is_abstract_method(node: ast.stmt) -> bool:
    return isinstance(node, FUNCTIONS) and "abstractmethod" in _decorators(node)


def _is_public_method(node: ast.stmt) -> bool:
    """A method or a property for other code to use."""
    return (
        isinstance(node, FUNCTIONS)
        and not node.name.startswith("_")
        and HOOKS.isdisjoint(_decorators(node))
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
    facts = FileFacts(names=_names(tree))
    dynamic: list[ast.Call] = []
    todo: list[tuple[ast.AST, Context]] = [(tree, frozenset())]
    while todo:
        node, inside = todo.pop()
        if isinstance(node, ast.Import | ast.ImportFrom):
            facts.contexts.setdefault(node.lineno, set()).update(inside)
            continue
        if isinstance(node, ast.Call) and _is_dynamic_import(node):
            dynamic.append(node)
        todo += _below(node, inside)
    facts.dynamic = tuple(
        DynamicImport(
            call.lineno, ast.get_source_segment(source, call) or "", _dynamic_target(call)
        )
        for call in sorted(dynamic, key=lambda call: (call.lineno, call.col_offset))
    )
    return facts


def _names(tree: ast.Module) -> Names:
    """What the module defines and imports at its top. The names a function imports are its
    own, so no class outside it can have one as a base."""
    statements = list(_top_statements(tree))
    imports = [s for s in statements if isinstance(s, ast.Import | ast.ImportFrom)]
    brought: dict[str, list[tuple[str, int]]] = defaultdict(list)
    for node in sorted(imports, key=lambda node: node.lineno):
        for alias in node.names:
            brought[_local_name(node, alias)].append((alias.name, node.lineno))
    return Names(
        definitions=tuple(_definition(s) for s in statements if isinstance(s, DEFINITIONS)),
        imported={name: tuple(origins) for name, origins in brought.items()},
    )


def _local_name(node: ast.Import | ast.ImportFrom, alias: ast.alias) -> str:
    """The name an import gives this file: `import a.b` gives it `a`."""
    if alias.asname:
        return alias.asname
    return alias.name.partition(".")[0] if isinstance(node, ast.Import) else alias.name


def _definition(node: ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef) -> Definition:
    public = not node.name.startswith("_")
    if not isinstance(node, ast.ClassDef):
        return Definition(node.name, public)
    abstract = _is_abstract_class(node)
    return Definition(
        node.name,
        public,
        abstract=abstract,
        data=not abstract and not DATA_DECORATORS.isdisjoint(_decorators(node)),
        behaves=any(_is_public_method(item) for item in node.body),
        bases=tuple(_dotted(base) for base in node.bases),
    )


def _top_statements(tree: ast.Module) -> Iterator[ast.AST]:
    """The statements outside any definition, also those under an `if`, `try` or `with`."""
    todo: list[ast.AST] = [tree]
    while todo:
        for node in _children(todo.pop()):
            if isinstance(node, BLOCKS):
                yield node
                if not isinstance(node, DEFINITIONS):
                    todo.append(node)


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
