# Instability, abstractness and zones

`archview metrics` prints Robert C. Martin's package metrics for every component. The
viewer uses the same numbers: View → Colour by → Instability or Zone colours the boxes
by them, and the link under the legend's buttons opens a panel that plots the current
view's boxes and explains them in short. This page is the longer version.

The metrics come from Martin's *Agile Software Development: Principles, Patterns and
Practices* (2002). Wikipedia's
[Software package metrics](https://en.wikipedia.org/wiki/Software_package_metrics)
page summarises them. archview uses the same formulas with one change of unit, described
under [Modules, not classes](#modules-not-classes).

## What `archview metrics` prints

On the demo in `examples/shop`:

```
component  Ca  Ce  I     A     D     zone
analytics  1   1   0.50  0.00  0.50  pain
api        2   7   0.78  0.12  0.10  main_sequence
db         1   2   0.67  0.00  0.33  pain
main       0   6   1.00  0.00  0.00  main_sequence
orders     9   0   0.00  0.18  0.82  pain
payments   1   1   0.50  0.00  0.50  pain
reports    1   1   0.50  0.00  0.50  pain
```

- **Ca** (afferent coupling): how many modules outside the component import something
  in it.
- **Ce** (efferent coupling): how many modules outside the component something in it
  imports.
- **I**, **A**, **D** and **zone**: below.

Both counts are distinct modules across the whole project, so a component's numbers do
not change with the level you are looking at in the viewer.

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

A is the share of a component's modules that are abstract.

- A Python module counts as abstract when it defines a class that subclasses `Protocol`
  or `ABC`, uses `metaclass=ABCMeta`, or has an `@abstractmethod`.
- A TypeScript file counts when it has an `abstract class`, or exports types and
  interfaces and no values.

An `__init__.py` that defines no class or function is left out of the count. It only
marks a package or re-exports names, so it has nothing that could be abstract
([ADR 0032](decisions/0032-a-bare-init-does-not-count-towards-abstractness.md)).

A component with 2 such modules out of 5 has A = 0.40. One abstract class is enough for
the whole module to count, even next to ten concrete classes.

## Distance and the zones

Code that much else depends on should be abstract, so that a change lands behind an
interface instead of in every caller. Code that nothing depends on can be concrete. Plot
A against I and the healthy components sit near the line from (I 0, A 1) to (I 1, A 0),
the **main sequence**. D = |A + I − 1| is the distance from it.

A component more than the threshold away from the line is in a zone. The threshold is
0.3 unless the rules file sets another:

```toml
[archview.metrics]
threshold = 0.3            # distance from the main sequence counted as healthy
fail_on_zones = ["pain"]   # optional: archview check fails when a component enters a zone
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
it rarely changes, such as settings, shared utilities or data models, leave it alone:
an interface added only to improve the number is more code that protects nobody.

In the shop, `orders` is in the zone of pain at D = 0.82: 9 modules import the
business rules, they import nothing, and only 2 of the 11 modules that count are
interfaces (A = 0.18). That is expected of business rules, which change rarely; the two
interfaces are where the database and the payment provider plug in. `analytics`, `db`,
`payments` and `reports` sit just inside the zone, at D = 0.33 to 0.50: each is imported
once and offers no abstraction to import instead. `analytics` used to sit at D = 1.00,
when 5 modules of the API imported it directly; now it implements the API's `Tracker`
interface and only `main` imports it. `api` and `main` are on the main sequence: unstable
and mostly concrete, the top of the app, where change belongs. Nothing here is in the
zone of uselessness; that takes abstract code that nothing imports.

## Modules, not classes

Martin and the Wikipedia page count classes: Ca and Ce count the classes in other
packages that depend on, or are depended on by, the package's classes, and A is the
share of a package's classes and interfaces that are abstract. archview counts modules
instead, because the module is the unit its model holds (ADR 0008):

- Ca and Ce count modules outside the component, not classes.
- A is the share of the component's modules that are abstract, where a module counts
  as abstract when one class in it is.

I and D use Martin's formulas unchanged. The numbers read the same way, but they are
coarser than a class-level tool's: a module with one `Protocol` and ten concrete classes
counts as fully abstract.

## Reading the chart in the viewer

The panel's chart puts every box of the current view on these axes: instability across,
abstractness up, with the two zones shaded and the main sequence dashed. Boxes at the
same point share one dot labelled with the first name and `+N`. Third-party boxes and
boxes with no dependencies are left out.

Hover a dot to light up its box in the diagram, or hover a box to find its dot. Click a
dot to flash its box. The chart follows you as you drill down.
