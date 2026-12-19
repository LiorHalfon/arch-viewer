# 35. A forbidden rule can follow indirect imports

Date: 2026-12-19

## Status

Accepted. Adds C23. Builds on ADR 0006 (checker semantics), ADR 0009 (`why`) and ADR 0018
(qualified names).

## Context

`check` compares direct imports with the rules. With `api` forbidden from `db`, the imports
`api -> billing -> db` pass, though a change in `db` can still reach `api`. `archview why
api db` shows the chain, but nothing fails on it. Writing the comparison page
(`docs/comparison.md`) showed this as the clearest gap next to import-linter, whose
`forbidden` contract follows chains by default.

The candidate was tried on a real backend before it was built. "`webapp.services` must not
reach `openai`" passes there today, and 7 imports lead to it through another package.

## Decision

- **`indirect = true` on a `[[archview.forbidden]]` rule.** The direct imports fail as
  before. So does every import that leaves `from` and leads to `to` through other code.

- **Off by default.** "`api` must not import `db` directly, go through a service" and
  "`api` must not depend on `db` at all" are two different rules, and the first is normal in
  layered code. Following chains by default would break it, and every rules file that says it.

- **Only `forbidden`.** `allowed` lists direct dependencies: with `api = ["billing"]` and
  `billing = ["db"]` the chain is what the file permits. `layers` and `independent` are
  short for direct rules and stay so. A chain between two layers can be forbidden by name.

- **One chain per import that leaves `from`**, the shortest, as that import is what the
  owner of `from` can drop. The kind stays `forbidden`, so an agent that reads the report
  needs no change to see the break. `imports` holds the imports that start the chains and
  `chains` the chains, in the same order: `chains[i][0]` is `imports[i]`. A problem with
  direct imports has no `chains` key, so a report without an indirect rule is what it was.
  The text report draws one chain and counts the rest.

- **The chain that runs comes first.** An import that leads to `to` at runtime shows that
  chain, even when one that only a type checker sees is shorter. `why` shows the shortest of
  all.

- **A chain is made of modules, not components**, with no step inside either end, as in
  `why`. `api` importing `billing.prices` is not a chain because `billing.invoice` imports
  `db`. Both now use `model/chains.py`.

- **`from = "*"` is every component by itself**, except the one `to` is in. It finds more
  than the plain rule when the last import of a chain is one no rule looks at: inside the
  component that `to` names a part of, in an ignored component, or outside the package of a
  nested rules file.

- **The baseline records the import that starts the chain.** A new import that leads to the
  same place fails. A known one that gets another way there does not.

- **An exception cuts a chain**, on any step, since an excepted import is exempt from
  everything (ADR 0006). One that lies on a way from `from` to `to` counts as used, even
  inside one component, where no other rule would look at it. Any other is still reported as
  unused.

- **A nested rules file follows chains through the whole project.** Its package is cut out
  of the model for every other rule, and a chain that leaves the package and comes back
  would pass unseen.

- **Its exceptions can name what lies outside the package.** A pattern is read below the
  package first, as before (issue #22), and in full when it matches no module there. This
  holds for direct imports too, so a nested file can now except an import of an outside
  package, which no pattern could name until now.

- **Refused, with a `ConfigError`, where it could not do what it says:**
  - with both ends in one component: rules see imports between components, so the chains
    would be checked and the direct imports not. In `openai.types -> openai`, where a
    component is named after the outside package it wraps, `to` means the package, so that
    rule works;
  - in `[[archview.workspace.forbidden]]`: each package is a model of its own (ADR 0012), so
    no chain can be followed from one into the next.

- **The viewer marks the line that starts the chain**, not the steps after it, which may be
  allowed. The line's card, its side panel and the sentence an agent gets say where it
  leads. The Rules panel lists the chain step by step.

## Consequences

- The rules file gains a key and the JSON a key, so the release that ships them is a minor
  one.
- On the backend above, the verdicts match import-linter's on 256 `forbidden` rules between
  its components, parts of them and outside packages.
- Importing `a.b.c` also runs `a/__init__.py` and `a/b/__init__.py`. Those are not steps of
  a chain, here or in grimp.
- Code left out with `exclude` is not in the model, so no chain passes through it. A
  component in `ignored` is, and chains do: it is left out of the rules, not of the code.
- Not covered: chains between workspace packages. In a plan (ADR 0025), an import that names
  a whole package instead of a module starts or ends a chain but is no step in the middle of
  one.
