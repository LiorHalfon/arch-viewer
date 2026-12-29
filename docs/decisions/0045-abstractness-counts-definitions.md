# 45. Abstractness counts public definitions, not modules

Date: 2026-12-23

## Status

Accepted. Replaces ADR 0032 and amends the metrics of ADR 0008. Amended by ADR 0048: data and
exceptions do not count, and a component with nothing to count has no A.

## Context

A module was abstract when one class in it was, and abstractness, A, was the share of
modules that are abstract. So a single file could only score 0 or 1, and one `Protocol`
next to 400 lines of concrete code scored 1.

Lior met this in a real backend. One file holds a `Protocol`, a class of 385 lines that
implements it, a dataclass and a public function, and the viewer called it 100% abstract.
It was not a rare case: of that backend's 84 abstract modules, 42 were
mostly concrete by lines.

Robert C. Martin's *Clean Architecture* (chapter 14) defines A for a component, never for
a file: abstract classes and interfaces ÷ classes. We read that in excerpts and readers'
notes, not in the book itself. His own
[dependency-checker](https://github.com/unclebob/dependency-checker) is for Clojure, where
most code is functions. It counts `defprotocol` and `defmulti` against all public
definitions: functions, macros and values.

## Decision

- **A = abstract definitions ÷ definitions.** A definition is a public class, interface or
  function at the top of a file.
- **Python:** a class or a function whose name does not start with `_`, also under an
  `if`, `try` or `with`. A class is abstract when it subclasses `Protocol` or `ABC`, uses
  `metaclass=ABCMeta`, or has an `@abstractmethod`, as before.
- **TypeScript:** an exported class, enum, interface or function, and an exported constant
  whose value is a function or a class. An `interface` and an `abstract class` are
  abstract. `export { a }` and `export default a` count what they name.
- **Not counted:** private names, methods, anything nested in another definition, imports
  and re-exports, constants, and TypeScript's `type` aliases.
- **A name counts once,** however often it is written: overloads, or one version per
  branch of an `if`. It is abstract only when every version is.
- **A box is drawn abstract when A is 1:** everything it defines is.
- **An arrow is still "to an abstraction" when the module it reaches defines one,** whatever
  else is in the file. A port often shares its file with the error it raises: the shop's
  `gateway.py` holds `PaymentGateway` and `PaymentDeclined`.
- The model carries two counts on each node, `definitions` and `abstractions`, in place of
  `abstract` and `bare`. The model JSON is schema 6.

Constants are where this leaves Martin's checker, which counts them. In the same backend,
one package has 153 public classes and functions, and 399 definitions with its constants.
They would have drowned out the rest.

## Consequences

- A drops almost everywhere, because an interface no longer speaks for its whole file. The
  backend goes from 0.17 to 0.05 as a whole. In the shop, `orders` goes from 0.18 to 0.11
  and `api` from 0.12 to 0.05. More components can enter the zone of pain, so a repo that
  sets `fail_on_zones` may see new problems.
- A file that defines nothing public has nothing to count: an empty `__init__.py`, a
  `settings.py` of constants, a file that could not be read. ADR 0032 needed a rule for the
  first; this one does not. A component with only such files has A = 0.
- An `interface` that only describes data, such as a React component's props, counts as
  abstract. The source does not say which kind it is.
- A TypeScript file that exports only `type` aliases used to be abstract. It now defines
  nothing.
- Not covered: a component wrapped in a call, such as `export const Card = memo(...)`,
  reads as a constant, and so does what a CommonJS file puts on `module.exports`.
- Not covered: which names an import brings in. An arrow that takes only a constant from a
  file with an interface is still drawn as going to an abstraction.
