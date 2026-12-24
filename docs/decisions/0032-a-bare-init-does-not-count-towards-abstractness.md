# 32. A bare `__init__.py` does not count towards abstractness

Date: 2026-12-19

## Status

Replaced by ADR 0045, which counts definitions, so a file without any has no say.

## Context

Abstractness, A, is the share of a component's modules that are abstract. Every module
with a file counted, `__init__.py` included. Most `__init__.py` files are empty or only
re-export names, so they can never be abstract, and each one pulled A down.

The worst case was the component the metrics should praise. A package holding one
`Protocol`, imported by three modules and importing nothing, has I = 0 and should have
A = 1. Its empty `__init__.py` made that A = 0.5 and D = 0.5: the zone of pain. No
Python package could reach A = 1 unless its `__init__.py` defined an abstraction
itself, and the viewer could not draw one as abstract.

Lior asked whether those files need to count at all.

## Decision

- An `__init__.py` that defines no class and no function is **bare**, and abstractness
  leaves it out of both sides of the ratio. One that defines a class or a function
  counts like any other module, so a `Protocol` in an `__init__.py` still counts.
- The rule is for `__init__.py` only. A `settings.py` that holds nothing but constants
  still counts: it is concrete code that others depend on.
- The viewer draws a package as abstract when every module that counts is abstract.
- Nothing else changes. Ca and Ce still count a bare `__init__.py`, because an import
  through a re-export is a real dependency, and so does the module count on a box.
- The extractor decides, since only it reads the source, and the model carries the
  answer as `bare` on each node. The model JSON is schema 5.

## Consequences

- A goes up, or stays the same, for every Python component that has a bare
  `__init__.py`. In the shop, `orders` goes from 0.15 to 0.18. A component near the
  threshold can leave the zone of pain. One can also enter the zone of uselessness, if
  it is abstract and little uses it.
- An `__init__.py` with code but no class or function, such as `app = Flask(__name__)`,
  is left out too. That is rare, and telling it apart from a `__version__` or a
  re-export inside a `try` would need a longer rule than it is worth.
- Not covered: a TypeScript `index.ts` that only re-exports values still counts as a
  concrete module.
