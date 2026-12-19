---
name: set-up-archview
description: Use when asked to set up, add or adopt archview in a repo, or to decide its dependency rules, including when archview.toml still allows every import that archview init found.
---

# Set up archview

`archview init` allows every import the repo has today, so a check that passes after it
proves nothing yet. The setup is done when a human has said which dependencies should not
exist and the rules say the same. You prepare those decisions, the human makes them, and
you write them down.

## 1. Write down today's imports

- If `arch-viewer --help` does not run, ask the human whether you may run
  `uv tool install arch-viewer`. The package named `archview` on PyPI is a different project.
- A TypeScript repo needs its own packages installed first (`npm ci`).
- Run `archview init` at the root of the repo. If it already has rules, in `archview.toml`
  or under `[tool.archview]` in `pyproject.toml`, keep them and go on.
- If the repo has several packages, or one component holds most of the code, read "Workspace
  mode" and "Rules inside a sub-package" in
  https://github.com/LiorHalfon/arch-viewer/blob/main/docs/06-using-archview-in-a-repo.md
  before you go on.

## 2. Show the structure

Run `archview . --watch` as a command of its own, in the background. It opens the viewer in
the human's browser, prints its address, and redraws when the rules change.

Read `archview graph` and `archview cycles`. `A -> B` means that A imports B.

Sort the components into three groups:

- **Business rules** are what the product does, such as `orders` and `pricing`.
- **Details** are how it does it: the database, the web API, email, a vendor.
- **Wiring** is the entry point that connects the two, such as `main`. It may import
  everything. If the repo has none, tell the human that it will need one: code that may no
  longer import the database has to be handed it from somewhere.

Arrows should point from details to business rules, so that a new database leaves the rules
alone. List these dependencies, leaving out the ones that start at the wiring:

- **Every arrow from a business rule to a detail**, such as `orders -> db`. Recommend
  forbidding it. The reverse, `db -> orders`, is the direction you want, so it stays allowed
  and off the list, even when the two form a cycle.
- **Every other cycle.** List both directions and recommend one to forbid.
- **Every skipped level.** `api` imports `orders`, `orders` imports `db`, and `api` imports
  `db` as well. Recommend forbidding `api -> db`.

`archview why A B` gives the file and line of each.

## 3. Ask for the decisions

Send one message with these four parts and the address of the viewer. Then end your turn:
steps 4 and 5 start from the answer.

1. **Dependencies to forbid.** First your three groups, so the human can correct them. Then one
   row for each dependency on your list: `A -> B`, the file and line, why it is there, and
   whether you would forbid it. Say that the rest stay allowed.
2. **Reasons to change.** A draft for every component, one reason each, that starts with
   "when". If a component needs two, say that it may be two components.
3. **Where the check runs.** GitHub Actions, pre-commit or both. Recommend what the repo
   already uses: look for `.github/workflows/` and `.pre-commit-config.yaml`.
4. **A paragraph for the agents.** Whether to add the rules for agents to the repo's
   `AGENTS.md` or `CLAUDE.md`.

If the human told you to go ahead without questions, forbid nothing. Do steps 4 and 5 with
your drafts, and put your list in the report as decisions still open.

## 4. Write the rules

Keep this order. The baseline records only what the rules fail on at that moment.

1. Delete each forbidden dependency from `[archview.allowed]`. One between two parts of the
   same component is not in this file: `archview init --root shop.orders` writes a second
   rules file for the parts of `shop.orders`, and steps 1 to 3 apply to that file too.
2. Set `fail_on_cycles = true`, and delete the comment about cycles above it.
3. Add the reasons, with a key for every component:

   ```toml
   [archview.change_reason]
   orders = "when the business changes how it sells"
   db = "when we change how orders are stored"
   ```

4. Run `archview check`. If it fails, run `archview check --update-baseline`. Today's
   problems then pass as known, and any new one fails. Fixing the code is separate work for
   the human to plan.

## 5. Run the check where nobody can skip it

For GitHub Actions, add this step after the checkout. In a TypeScript repo it goes after
Node and the repo's packages are installed.

```yaml
- uses: LiorHalfon/arch-viewer@latest
```

For pre-commit, add this to `.pre-commit-config.yaml`, then run
`pre-commit autoupdate --repo https://github.com/LiorHalfon/arch-viewer`:

```yaml
repos:
  - repo: https://github.com/LiorHalfon/arch-viewer
    rev: v0.10.0
    hooks:
      - id: archview
```

For the agents' paragraph, copy the body of the `architecture-rules` skill under the heading
`## Architecture rules`.

## Done when

- `archview check` exits 0 with `fail_on_cycles = true` and no warning about a missing
  `change_reason`.
- Every dependency the human rejected is gone from `[archview.allowed]`.
- The human has the list of known problems, and knows that `archview.toml` and
  `archview-baseline.json` both need to be committed.
- You have stopped the viewer you started, by its own task or process id. The human may have
  others open.

From here on the rules file is the human's to change, and `architecture-rules` applies.
