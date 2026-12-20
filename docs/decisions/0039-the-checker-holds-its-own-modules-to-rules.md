# 39. The checker holds its own modules to rules

Date: 2026-12-20

## Status

Accepted. Uses ADR 0016 (a rules file inside a sub-package) and ADR 0031 (one reason to
change) on archview itself. Moves what ADR 0012 put in `rules/check.py`.

## Context

`rules/check.py` had grown to about 1,200 lines. ADR 0038 was the reason to split it, but
the root `archview.toml` sees `rules` as one component, so nothing would have kept the
modules apart afterwards.

Writing down what each module may import, and its one reason to change, showed four
dependencies that made no sense:

- `workspace.py` imported three private functions of `check.py`, and one of `config.py`. The
  rules between a workspace's packages are the rules between components, and had no home of
  their own.
- `config.py` was both the rules as data and the TOML reader, so everything that looks at a
  rule depended on how the file is read.
- `edges.py` and `init.py` imported `report.py`, what comes out of a check, for a type alias
  and for the wording of a message.
- `check.py` also refused rules that could never fire and followed indirect imports. Its
  reason to change needed an "and" twice.

## Decision

- **`src/archview/rules/archview.toml` says what each module of `rules` may import**, and
  gives each its reason to change. `archview check` and `tests/test_self_check.py` hold it.

- **The rules go in as plain data and the report comes out as plain data.** `config.py` is
  what a rules file can say, `report.py` what a check can find. Neither imports anything
  else in `rules`.

- **`rules_file.py` finds, reads and validates the file.** Nothing in `rules` imports it:
  whoever opens a project reads its rules and hands them over.

- **`problems.py` holds grouped imports against the rules**, for the components of a project
  and for the packages of a workspace alike.

- **What is left of `check.py` puts a check together**, and works out the metrics and their
  zones. `refused.py` turns away rules that could never fire, `indirect.py` follows chains
  (ADR 0035), `edges.py` groups the imports, and `notices.py` has one function per kind of
  notice.

- **`Pair`, the two names a line connects, is in `model/graph.py`.** `rules` and `render` had
  three definitions of it.

## Consequences

- A new import between these modules is a change to that rules file, which a human decides.
- A new module in `rules` fails the check until it is declared, and needs a reason to change
  for the self check to pass.
- Code that imported `load_config`, `find_config` or `parse_config` from `rules.config`
  imports them from `rules.rules_file`.
