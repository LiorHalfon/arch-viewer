# 48. Data and exceptions do not count towards abstractness

Date: 2026-12-26

## Status

Accepted. Amends ADR 0045.

## Context

ADR 0045 made abstractness, A, the share of public definitions that are abstract. Every
class counted, whatever it was for.

Lior found two files in the shop where that reads wrong. `gateway.py` defines the
`PaymentGateway` protocol and `PaymentDeclined`, the error it raises. The error is part of
what the interface promises, yet it made the file half concrete. `order.py` defines two
dataclasses, so it scored 0 and landed in the zone of pain. The advice for that zone is to
put an interface in front of the part that changes, and a dataclass has nothing to put one
in front of.

We tried three rules on Lior's backend, where 283 files were in the zone of pain:

| Left out of the count | Files that leave the zone of pain |
|---|---|
| Exceptions | 13 |
| Exceptions, and data without a method | 46 |
| Exceptions, and all data | 76 |

Every row also gives a file with nothing to count no zone, which is 10 files on its own.

## Decision

- **A counts the definitions that do something.** Exceptions and plain data are left out of
  both sides of the ratio.
- **An exception** is a class that inherits from a built-in one, or from an outside base
  whose name ends in `Error` or `Exception`. It never counts, whatever methods it has.
- **Plain data in Python** is a dataclass, an attrs class, a Pydantic model, a named tuple,
  a typed dict or an enum. It counts once it has a public method or property, its own or one
  inherited from the project: the shop's `Cart` has `add` and `subtotal`, so it is code.
  Pydantic's validators and serializers are not methods for this purpose.
- **Plain data in TypeScript** is an enum, or an `interface` with no function in it. A class
  is never data. An interface that extends something archview cannot see still counts,
  because what it extends may have functions.
- **A `Protocol` or an `ABC` is always abstract,** also when it only names values. Its author
  said it is an interface.
- **Constants still do not count** (ADR 0045).
- **When nothing counts, there is no A.** Then there is no distance either, and the zone is
  `unmeasured`, which the viewer shows as "nothing to measure". `fail_on_zones` never fails
  for it. A component with no dependencies stays `isolated`.
- **A base is followed to the file that defines it.** `class UserOut(CamelModel)` is data
  because `CamelModel`, in another file, is a Pydantic model. `extract/definitions.py` does
  this for both languages. It goes by the imports grimp and tsc have already resolved, so it
  is no import resolver.

We did not count data as abstract. A file of 50 dataclasses would then have a perfect score,
and changing one field can still break every file that imports it.

We did not leave out data that has methods. That is the last row of the table, and it hides
code like `Cart`.

## Consequences

- A goes up or stays the same almost everywhere in Python. In the shop, `orders` goes from
  0.11 to 0.17 and `api` from 0.05 to 0.08. No component of the shop, of the backend or of
  archview changes zone, except those with nothing to count. The change shows inside a
  package, on single files.
- In TypeScript A can go down. ADR 0045 counted an `interface` that only describes data as
  abstract. In Lior's app, 60 of 93 exported interfaces
  have no function in them. An arrow to a file of such interfaces is no longer "to an
  abstraction".
- A small file with an interface, the class that uses it and some data can enter the zone of
  uselessness: with the data gone, the interface is half of what is left. Two of the
  backend's files do.
- The shop's `main` has no zone now. It holds `app = ...` and no public function.
- A box that a plan adds (ADR 0025) has no zone until it is built. It used to be in the zone
  of pain.
- `abstractness` can be `null` in the JSON of `graph`, `metrics` and `check`. The model
  stays at schema 6: `definitions` and `abstractions` count fewer things, and no release has
  had them yet.
- This is further from Martin, who counts every class.
- Not covered: a TypeScript property whose type is a named function type,
  `onPress: PressHandler`, does not read as a function. Neither does what an interface
  inherits through a `type` alias.
- Not covered: a data class from a library archview does not know, such as msgspec, counts
  as a class.
