# Instability, abstractness and zones

`archkeep metrics` prints Robert C. Martin's package metrics for every component. The
viewer uses the same numbers: View → Colour by → Instability or Zone colours the boxes
by them, and the link under the legend's buttons opens a panel that plots the current
view's boxes and explains them in short. This page is the longer version.

The metrics come from Martin's *Agile Software Development: Principles, Patterns and
Practices* (2002). Wikipedia's
[Software package metrics](https://en.wikipedia.org/wiki/Software_package_metrics)
page summarises them. archkeep uses the same formulas with a change of unit, described
under [How this differs from Martin](#how-this-differs-from-martin).

## What `archkeep metrics` prints

On the demo in `examples/shop`:

```
component  Ca  Ce  I     A     D     zone
analytics  1   1   0.50  0.00  0.50  pain
api        2   7   0.78  0.08  0.14  main_sequence
db         1   2   0.67  0.00  0.33  pain
main       0   6   1.00  -     -     unmeasured
orders     9   0   0.00  0.17  0.83  pain
payments   1   1   0.50  0.00  0.50  pain
reports    1   1   0.50  0.00  0.50  pain
```

- **Ca** (afferent coupling): how many modules outside the component import something
  in it.
- **Ce** (efferent coupling): how many modules outside the component something in it
  imports.
- **I**, **A**, **D** and **zone**: below.

Both counts are distinct modules across the whole project, so a component's numbers do
not change with the level you are looking at in the viewer, or with the rules file that
checks it
([ADR 0046](https://github.com/LiorHalfon/archkeep/blob/main/docs/decisions/0046-instability-counts-the-whole-project.md)). The
lines are about the boxes on screen, so a box can have no lines and still have an
instability.

The viewer's metrics table shows the same Ca and Ce. Between the packages of a workspace it
shows "In" and "Out" instead, the imports from and to the other packages, because these
metrics are not worked out there.

## Instability, I

I = Ce ÷ (Ca + Ce). It says how much a component leans on others compared with how
much others lean on it.

- **I = 0**: other code imports it and it imports nothing. A change to it can break
  everything that depends on it, so it is expensive to change. `orders` is 0: 9 modules
  elsewhere import it and it imports nothing.
- **I = 1**: it imports other code and nothing imports it. Nothing breaks when it
  changes. `main` is 1: it imports from 6 modules and nothing imports it.

A component with no imports either way has no instability. Its zone is `isolated`, which
the viewer shows as "no dependencies".

## Abstractness, A

A is the share of a component's public classes, interfaces and functions that are
abstract ([ADR 0045](https://github.com/LiorHalfon/archkeep/blob/main/docs/decisions/0045-abstractness-counts-definitions.md)). Only code that
does something counts, so exceptions and plain data are left out
([ADR 0048](https://github.com/LiorHalfon/archkeep/blob/main/docs/decisions/0048-data-and-exceptions-do-not-count-towards-abstractness.md)).

| | Counted | Abstract |
|---|---|---|
| Python class whose name does not start with `_` | yes | when it subclasses `Protocol` or `ABC`, uses `metaclass=ABCMeta`, or has an `@abstractmethod` |
| Python function whose name does not start with `_` | yes | no |
| Python dataclass, attrs class, Pydantic model, `NamedTuple`, `TypedDict` or `Enum` | when it has a public method or property | no |
| TypeScript: exported `interface` | when it has a function in it, or extends something archkeep cannot see | yes |
| TypeScript: exported class | yes | when it is an `abstract class` |
| TypeScript: exported function | yes | no |
| TypeScript: exported enum | no | |
| Exceptions, in either language | no | |
| Private names, methods, nested definitions, constants, `type` aliases, re-exports | no | |

A component with one interface, two classes that implement it and a function has
A = 1 ÷ 4 = 0.25. Add an exception and three dataclasses and it is still 0.25: there is no
behaviour in them that could sit behind an interface.

What a class inherits counts too, also from another file of the project. A class is data
when its base is a Pydantic model, and it is code when its base has a public method.

A component with nothing to count has no A, no distance and no zone. The command prints `-`
and `unmeasured`; the viewer says "nothing to measure". The usual ones hold only data
classes, only exceptions, only constants, or an `__init__.py` that passes names on.
`fail_on_zones` never fails for them. In the shop, `main` is one: it holds `app = ...` and
no public function.

## Distance and the zones

Code that much else depends on should be abstract, so that a change lands behind an
interface instead of in every caller. Code that nothing depends on can be concrete. Plot
A against I and the healthy components sit near the line from (I 0, A 1) to (I 1, A 0),
the **main sequence**. D = |A + I − 1| is the distance from it.

A component more than the threshold away from the line is in a zone. The threshold is
0.3 unless the rules file sets another:

```toml
[archkeep.metrics]
threshold = 0.3            # distance from the main sequence counted as healthy
fail_on_zones = ["pain"]   # optional: archkeep check fails when a component enters a zone
ignore = ["orders"]        # components fail_on_zones leaves alone
```

- **Zone of pain** (A + I below 1 − threshold, bottom left): stable and concrete. Much
  imports it and it offers no interface, so every change spreads.
- **Zone of uselessness** (A + I above 1 + threshold, top right): abstract and
  unstable. Interfaces that little or nothing uses.
- **Main sequence**: within the threshold of the line.

Despite its name, the zone of pain is a question, not a fault: **does this code change
often?** The metrics only see the imports, so they cannot answer it; the git history
can. If the code changes often, put an interface in front of the part that changes. If
it rarely changes, such as shared utilities or business rules, leave it alone: an
interface added only to improve the number is more code that protects nobody.

In the shop:

- **`orders` is in the zone of pain**, at D = 0.83. 9 modules import the business rules, they
  import nothing, and only 2 of the 12 definitions that count are interfaces (A = 0.17). That
  is expected: business rules change rarely. The two interfaces are where the database and
  the payment provider plug in.
- **`analytics`, `db`, `payments` and `reports` sit just inside the zone**, at D = 0.33 to
  0.50. Each is imported once and offers no abstraction to import instead. `analytics` used
  to be at D = 1.00, when 5 modules of the API imported it directly. Now it implements the
  API's `Tracker` interface and only `main` imports it.
- **`api` is on the main sequence.** It is unstable and mostly concrete, near the top of the
  app, where change belongs.
- **Nothing is in the zone of uselessness.** That takes abstract code that nothing imports.

## How this differs from Martin

Martin counts classes. archkeep counts what it can see in Python and TypeScript, where much
of the code is functions:

- **Ca and Ce count modules** outside the component, not classes, because the module is
  the unit archkeep's model holds (ADR 0008).
- **Ce counts the modules that are imported.** That is the reading on the Wikipedia page.
  *Clean Architecture* words it the other way round: the classes inside the component that
  depend on something outside.
- **A counts functions as well as classes.** Martin's own
  [dependency-checker](https://github.com/unclebob/dependency-checker) does too, for
  Clojure. It also counts public constants, which archkeep leaves out: they would outnumber
  everything else.
- **A leaves out data and exceptions.** Martin counts every class.

I and D are then worked out with Martin's formulas.

## Reading the chart in the viewer

The panel's chart puts every box of the current view on these axes: instability across,
abstractness up, with the two zones shaded and the main sequence dashed. Boxes at the
same point share one dot labelled with the first name and `+N`. Third-party boxes, boxes
with no dependencies and boxes with nothing to measure are left out.

Hover a dot to light up its box in the diagram, or hover a box to find its dot. Click a
dot to flash its box. The chart follows you as you drill down.
